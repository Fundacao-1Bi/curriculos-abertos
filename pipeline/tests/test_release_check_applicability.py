"""Current applicability must be proven separately from source reconciliation."""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pymupdf
import release_check
from reconciliation import source_scope_sha256


AS_OF = '2026-11-02'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def add_pdf(path, text):
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    document.save(path)
    document.close()


class SourceApplicability(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.original_root = release_check.ROOT
        release_check.ROOT = self.root
        (self.root / 'data/manifests/reconciliation').mkdir(parents=True)
        self.source_pdf = self.root / 'published.pdf'
        self.authority_pdf = self.root / 'approval.pdf'
        add_pdf(self.source_pdf, 'Official curriculum edition for Sao Paulo.')
        add_pdf(self.authority_pdf, 'Article 1 establishes the current curriculum scope.')
        self.review = self.root / 'independent-review.md'
        self.review.write_text('Independent documentary review fixture.\n')
        self.source = {
            'id': 'isolated-source', 'uf': 'SP', 'sha256': sha(self.source_pdf),
            'local_path': 'published.pdf', 'official_url': 'https://efape.sp.gov.br/curriculum',
            'artifact_url': 'https://efape.sp.gov.br/published.pdf',
            'normative_parts': ['Part A'], 'stages': ['EI'], 'components': ['Campo A'],
            'stage_component_inventory': {'EI': ['Campo A']},
        }
        self.entry = {
            'source_id': self.source['id'],
            'source_artifact_sha256': self.source['sha256'],
            'source_scope_sha256': source_scope_sha256(self.source),
            'status': 'in_force', 'valid_from': AS_OF, 'valid_until': None,
            'validity_basis': 'Official approval and current source publication.',
            'caveats': [],
            'authority_evidence': [
                {
                    'role': 'official_source_publication',
                    'official_url': self.source['artifact_url'],
                    'locator': 'Physical page 1',
                    'excerpt': 'Official curriculum edition for Sao Paulo.',
                    'artifact_path': 'published.pdf', 'artifact_sha256': sha(self.source_pdf),
                    'physical_page': 1,
                },
                {
                    'role': 'approval', 'official_url': 'https://cee.sp.gov.br/approval.pdf',
                    'locator': 'Article 1, physical page 1',
                    'excerpt': 'Article 1 establishes the current curriculum scope.',
                    'artifact_path': 'approval.pdf', 'artifact_sha256': sha(self.authority_pdf),
                    'physical_page': 1,
                },
            ],
        }
        self.report_path = self.root / 'applicability.json'

    def tearDown(self):
        release_check.ROOT = self.original_root
        self.temp.cleanup()

    def write_report(self):
        report = {
            'schema_version': 'source-applicability/1.0', 'as_of': AS_OF,
            'review': {
                'producer': {'actor_type': 'automated', 'actor_id': 'agent:author', 'method': 'fixture'},
                'independent_auditor': {'actor_type': 'automated', 'actor_id': 'agent:auditor', 'method': 'fixture'},
                'evidence_path': 'independent-review.md', 'evidence_sha256': sha(self.review),
            },
            'sources': [self.entry],
        }
        self.report_path.write_text(json.dumps(report, sort_keys=True) + '\n')
        self.source['applicability_evidence'] = {
            'path': 'applicability.json', 'sha256': sha(self.report_path),
        }

    def issues(self):
        return release_check.applicability_evidence_issues(self.source, AS_OF)

    def test_complete_hash_pinned_current_evidence_passes(self):
        self.write_report()
        self.assertEqual(self.issues(), [])

    def test_missing_applicability_report_fails_closed(self):
        self.assertEqual(self.issues()[0]['issue'], 'source_applicability_evidence_missing')

    def test_status_flag_without_current_authority_evidence_fails(self):
        self.entry['status'] = 'unknown'
        self.write_report()
        self.assertTrue(any(issue['issue'] == 'source_applicability_not_in_force' for issue in self.issues()))

    def test_future_effective_source_does_not_satisfy_current_scope(self):
        self.entry['valid_from'] = '2026-11-03'
        self.write_report()
        self.assertTrue(any(issue['issue'] == 'source_applicability_not_yet_effective' for issue in self.issues()))

    def test_expired_source_does_not_satisfy_current_scope(self):
        self.entry['valid_until'] = '2026-11-01'
        self.write_report()
        self.assertTrue(any(issue['issue'] == 'source_applicability_expired' for issue in self.issues()))

    def test_effective_date_boundaries_are_inclusive(self):
        self.entry['valid_from'] = AS_OF
        self.entry['valid_until'] = AS_OF
        self.write_report()
        self.assertEqual(self.issues(), [])

    def test_report_hash_mismatch_fails(self):
        self.write_report()
        self.source['applicability_evidence']['sha256'] = '0' * 64
        self.assertEqual(self.issues()[0]['issue'], 'source_applicability_report_invalid')

    def test_report_bound_to_another_source_or_scope_fails(self):
        self.entry['source_artifact_sha256'] = '0' * 64
        self.write_report()
        self.assertTrue(any(issue['issue'] == 'source_applicability_source_or_scope_binding_mismatch' for issue in self.issues()))

    def test_non_official_authority_locator_fails(self):
        self.entry['authority_evidence'][1]['official_url'] = 'https://example.org/approval.pdf'
        self.write_report()
        self.assertTrue(any(issue['issue'] == 'source_applicability_authority_locator_invalid' for issue in self.issues()))

    def test_nonliteral_or_adulterated_anchor_fails(self):
        self.entry['authority_evidence'][1]['excerpt'] = 'Article 1 says this edition was approved.'
        self.write_report()
        self.assertTrue(any(issue['issue'] == 'source_applicability_authority_artifact_invalid' for issue in self.issues()))

    def test_source_publication_must_bind_to_published_bundle_artifact(self):
        self.entry['authority_evidence'][0]['artifact_sha256'] = '0' * 64
        self.write_report()
        issues = self.issues()
        self.assertTrue(any(issue['issue'] == 'source_applicability_authority_artifact_invalid' for issue in issues))
        self.assertTrue(any(issue['issue'] == 'source_applicability_official_publication_not_bound_to_bundle_artifact' for issue in issues))

    def test_independent_review_is_required(self):
        self.write_report()
        self.review.write_text('Changed after report creation.\n')
        self.assertTrue(any(issue['issue'] == 'source_applicability_independent_review_missing_or_invalid' for issue in self.issues()))


if __name__ == '__main__':
    unittest.main()
