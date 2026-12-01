import hashlib
import json
import gzip
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import se_em_sample_attestation as att
from distribution import canonical


def sha(value):
    return hashlib.sha256(value).hexdigest()


def canonical_sha(value):
    return sha(canonical(value))


class SeEmAttestationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.selector_path = 'selector.json'
        self.attestation_path = 'attestations.json'
        self.review_path = 'review.json'
        self.image_path = 'page-image.bin'
        self.receipt_path = 'render-receipt.json'
        self.review_subject = 'b' * 64
        replay = {
            'schema': 'se-current-selector-replay-ca-b955-luna-v1',
            'candidate': {'manifest_sha256': att.MANIFEST_SHA256, 'source_id': att.SOURCE_ID,
                          'source_sha256': att.SOURCE_PDF_SHA256},
            'input_universe': {'basis': 'all current candidate manifest item shards, same complete-universe unit as historic selector',
                               'candidate_item_count': 211363, 'decoded_records': 211363},
            'output': {'selected_count': 1, 'selected_items': [{
                'item_id': 'ca:se-curriculo-em:9cd2b21f5146a17872fe', 'code': 'EM13LGG102',
                'page': 40, 'stage': 'EM', 'component': 'Linguagens e suas Tecnologias'}]},
        }
        selector_bytes = json.dumps(replay, sort_keys=True).encode()
        (self.root / self.selector_path).write_bytes(selector_bytes)
        self.selector_sha = sha(selector_bytes)
        self.item = {'id': 'ca:se-curriculo-em:9cd2b21f5146a17872fe', 'source_id': att.SOURCE_ID,
                     'uf': 'SE', 'code': 'EM13LGG102', 'text': 'Texto curricular visual revisado.',
                     'positions': [{'stage': 'EM', 'area': 'Linguagens e suas Tecnologias'}],
                     'evidence': [{'source_id': att.SOURCE_ID, 'page': 40, 'excerpt': 'Texto curricular visual revisado.',
                                   'locator': 'table:0/row:0/cell:1'}]}
        self.sample = {'item_id': self.item['id'], 'source_id': att.SOURCE_ID, 'uf': 'SE', 'stage': 'EM',
                       'component': 'Linguagens e suas Tecnologias', 'code': self.item['code'], 'page': 40,
                       'artifact_sha256': att.SOURCE_PDF_SHA256, 'text_sha256': sha(self.item['text'].encode()),
                       'literal_text_in_page': False, 'method': 'reviewed-horizontal-line-wrap-spans/1',
                       'actor_type': None, 'actor_id': '/root/uf_closeability_scan'}
        unit = {'label': 'Linguagens p22-89', 'page_start': 22, 'page_end': 89, 'evidence_page': 40,
                'stratum': 'Linguagens', 'excerpt': 'Tabela curricular', 'expected_learning_count': 1,
                'item_ids': [self.item['id']]}
        self.census = {'stage': 'EM', 'component': self.sample['component'], 'artifact_sha256': att.SOURCE_PDF_SHA256,
                       'independent_of_extraction': True, 'method': 'visual source census', 'reviewer': 'reviewer',
                       'units': [unit]}
        self.source = {'id': att.SOURCE_ID, 'sha256': att.SOURCE_PDF_SHA256,
                       'progressive_census': [self.census]}
        self.review = {'reviewer_id': 'test-visual-reviewer',
                       'reviewed_at': '2026-11-16', 'verdict': 'accepted',
                       'subject_sha256': self.review_subject}
        review_bytes = json.dumps(self.review, sort_keys=True).encode()
        (self.root / self.review_path).write_bytes(review_bytes)
        self.review_pin = {'path': self.review_path, 'sha256': sha(review_bytes)}
        image_bytes = b'synthetic page image bytes'
        (self.root / self.image_path).write_bytes(image_bytes)
        self.image_sha = sha(image_bytes)
        receipt = {'manifest_sha256': att.MANIFEST_SHA256, 'source_pdf_sha256': att.SOURCE_PDF_SHA256,
                   'page': 40, 'image_sha256': self.image_sha, 'code': self.item['code'],
                   'component': self.sample['component']}
        receipt_bytes = json.dumps(receipt, sort_keys=True).encode()
        (self.root / self.receipt_path).write_bytes(receipt_bytes)
        self.record = {'item_id': self.item['id'], 'version': 'source-census-position-visual/1',
                       'sample_sha256': canonical_sha(self.sample), 'item_sha256': canonical_sha(self.item),
                       'text_sha256': self.sample['text_sha256'], 'positions_sha256': canonical_sha(self.item['positions']),
                       'evidence_sha256': canonical_sha(self.item['evidence']), 'method': self.sample['method'],
                       'actor_type': self.sample['actor_type'], 'actor_id': self.sample['actor_id'],
                       'page': self.sample['page'],
                       'literal_text_in_page': False, 'census_sha256': canonical_sha(self.census),
                       'unit_sha256': canonical_sha(unit), 'selection_disposition': 'selected_current_replay',
                       'selector_replay': {'path': self.selector_path, 'sha256': self.selector_sha},
                       'visual_subject_sha256': self.review_subject,
                       'visual_reviewer_id': 'test-visual-reviewer',
                       'visual_review_pin': self.review_pin,
                       'visual_review': {'manifest_sha256': att.MANIFEST_SHA256,
                                         'source_pdf_sha256': att.SOURCE_PDF_SHA256,
                                         'page': 40, 'code': self.item['code'],
                                         'component': self.sample['component'],
                                         'page_image': {'path': self.image_path, 'sha256': self.image_sha},
                                         'render_receipt': {'path': self.receipt_path,
                                                            'sha256': sha(receipt_bytes)},
                                         'locator': {'region': 'table:0/row:0/cell:1',
                                                     'page_image_sha256': self.image_sha}}}
        self.review_subject = att._visual_subject_sha(self.record)
        self.record['visual_subject_sha256'] = self.review_subject
        self.review['subject_sha256'] = self.review_subject
        review_bytes = json.dumps(self.review, sort_keys=True).encode()
        (self.root / self.review_path).write_bytes(review_bytes)
        self.review_pin = {'path': self.review_path, 'sha256': sha(review_bytes)}
        self.record['visual_review_pin'] = self.review_pin
        self.write_sidecar([self.record])

    def tearDown(self):
        self.temp.cleanup()

    def write_sidecar(self, records):
        sidecar = {'schema': 'curriculos/se-em-source-sample-attestations/1',
                   'kind': 'source_level_attestation_records_not_publication_samples',
                   'candidate': {'manifest_sha256': att.MANIFEST_SHA256, 'source_id': att.SOURCE_ID,
                                 'source_pdf_sha256': att.SOURCE_PDF_SHA256},
                   'records': records}
        (self.root / self.attestation_path).write_text(json.dumps(sidecar, sort_keys=True))

    def sidecar_sha(self):
        return sha((self.root / self.attestation_path).read_bytes())

    def trusted_reviewers(self):
        return frozenset({'test-visual-reviewer', 'test-item-reviewer'})

    def reviewers(self):
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()), \
                patch.object(att, 'TRUSTED_REVIEWER_IDS', self.trusted_reviewers()), \
                patch.object(att, 'SELECTOR_REPORT_PATH', self.selector_path), \
                patch.object(att, 'SELECTOR_REPORT_SHA256', self.selector_sha):
            return att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)

    def test_exact_position_and_selector_proof_passes_without_sample_mutation(self):
        original = json.dumps(self.sample, sort_keys=True)
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()), \
                patch.object(att, 'TRUSTED_REVIEWER_IDS', self.trusted_reviewers()), \
                patch.object(att, 'SELECTOR_REPORT_PATH', self.selector_path), \
                patch.object(att, 'SELECTOR_REPORT_SHA256', self.selector_sha):
            position, transcription, selected = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
            self.assertTrue(position(self.item, self.source, self.sample))
            self.assertFalse(transcription(self.item, self.source, self.sample))
            self.assertTrue(selected(self.item, self.source, self.sample))
        self.assertEqual(json.dumps(self.sample, sort_keys=True), original)

    def test_sidecar_pin_and_trusted_reviewer_identity_are_required(self):
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'ATTESTATION_SHA256', '0' * 64), \
                patch.object(att, 'TRUSTED_REVIEWER_IDS', self.trusted_reviewers()):
            position, _, _ = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
            self.assertFalse(position(self.item, self.source, self.sample))
        author = self.sample['actor_id']
        self.record['visual_reviewer_id'] = author
        self.review['reviewer_id'] = author
        self.review['subject_sha256'] = att._visual_subject_sha(self.record)
        review_bytes = json.dumps(self.review, sort_keys=True).encode()
        (self.root / self.review_path).write_bytes(review_bytes)
        self.record['visual_subject_sha256'] = self.review['subject_sha256']
        self.record['visual_review_pin'] = {'path': self.review_path, 'sha256': sha(review_bytes)}
        self.write_sidecar([self.record])
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()), \
                patch.object(att, 'TRUSTED_REVIEWER_IDS', frozenset({author})), \
                patch.object(att, 'SELECTOR_REPORT_PATH', self.selector_path), \
                patch.object(att, 'SELECTOR_REPORT_SHA256', self.selector_sha):
            position, _, _ = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
            self.assertFalse(position(self.item, self.source, self.sample))

    def test_sample_method_actor_position_and_census_mismatches_fail(self):
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'SELECTOR_REPORT_PATH', self.selector_path), \
                patch.object(att, 'SELECTOR_REPORT_SHA256', self.selector_sha):
            position, _, _ = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
            self.assertFalse(att._validate_selector(self.root, self.record,
                              dict(self.sample, component='Língua Portuguesa')))
            for field, value in [('method', 'rewritten'), ('actor_id', 'invented'),
                                 ('actor_type', 'human'), ('page', 41), ('component', 'Outro'),
                                 ('literal_text_in_page', True)]:
                sample = dict(self.sample, **{field: value})
                self.assertFalse(position(self.item, self.source, sample), field)
            source = json.loads(json.dumps(self.source))
            source['progressive_census'][0]['units'][0]['item_ids'] = ['different']
            self.assertFalse(position(self.item, source, self.sample))

    def test_stale_manifest_or_selector_pin_fails_closed(self):
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'SELECTOR_REPORT_PATH', self.selector_path), \
                patch.object(att, 'SELECTOR_REPORT_SHA256', self.selector_sha):
            position, _, selected = att.make_se_em_sample_reviewers(self.root, '0' * 64)
            self.assertFalse(position(self.item, self.source, self.sample))
            self.assertFalse(selected(self.item, self.source, self.sample))
            self.record['selector_replay']['sha256'] = '0' * 64
            self.write_sidecar([self.record])
            with patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()):
                position, _, _ = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
                self.assertFalse(position(self.item, self.source, self.sample))

    def test_p150_manual_observation_never_counts_as_selector_coverage(self):
        manual = 'ca:se-curriculo-em:5c64923232521ef105d0'
        item = dict(self.item, id=manual, code='EM13CHS101',
                    positions=[{'stage': 'EM', 'area': 'Ciências Humanas e Sociais Aplicadas'}],
                    evidence=[{'source_id': att.SOURCE_ID, 'page': 150, 'excerpt': 'Texto manual'}])
        sample = dict(self.sample, item_id=manual, code=item['code'], page=150,
                      component='Ciências Humanas e Sociais Aplicadas')
        unit = {'label': 'CHSA', 'page_start': 150, 'page_end': 150, 'evidence_page': 150,
                'stratum': 'CHSA', 'excerpt': 'CHSA', 'expected_learning_count': 1, 'item_ids': [manual]}
        source = dict(self.source, progressive_census=[dict(self.census, component=sample['component'], units=[unit])])
        record = dict(self.record, item_id=manual, sample_sha256=canonical_sha(sample), item_sha256=canonical_sha(item),
                      text_sha256=sample['text_sha256'], positions_sha256=canonical_sha(item['positions']),
                      evidence_sha256=canonical_sha(item['evidence']), census_sha256=canonical_sha(source['progressive_census'][0]),
                      page=150,
                      unit_sha256=canonical_sha(unit), selection_disposition='supplemental_manual_not_for_stratum_coverage',
                      selector_replay=None, manual_selection_rationale=None)
        record['visual_review'] = dict(record['visual_review'], page=150, code=item['code'], component=sample['component'])
        receipt = {'manifest_sha256': att.MANIFEST_SHA256, 'source_pdf_sha256': att.SOURCE_PDF_SHA256,
                   'page': 150, 'image_sha256': self.image_sha, 'code': item['code'],
                   'component': sample['component']}
        receipt_bytes = json.dumps(receipt, sort_keys=True).encode()
        (self.root / self.receipt_path).write_bytes(receipt_bytes)
        record['visual_review']['render_receipt'] = {'path': self.receipt_path, 'sha256': sha(receipt_bytes)}
        self.review['subject_sha256'] = att._visual_subject_sha(record)
        review_bytes = json.dumps(self.review, sort_keys=True).encode()
        (self.root / self.review_path).write_bytes(review_bytes)
        record['visual_subject_sha256'] = self.review['subject_sha256']
        record['visual_review_pin'] = {'path': self.review_path, 'sha256': sha(review_bytes)}
        self.write_sidecar([record])
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()), \
                patch.object(att, 'TRUSTED_REVIEWER_IDS', self.trusted_reviewers()), \
                patch.object(att, 'SELECTOR_REPORT_PATH', self.selector_path):
            position, _, selected = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
            self.assertTrue(position(item, source, sample))
            self.assertFalse(selected(item, source, sample))
            record['selection_disposition'] = 'selected_current_replay'
            self.write_sidecar([record])
            position, _, selected = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256)
            self.assertFalse(position(item, source, sample))
            self.assertFalse(selected(item, source, sample))

    def test_p79_visual_transcription_is_separate_and_reconciles_dash_census(self):
        item_id = 'ca:se-curriculo-em:0f56ca960e3c69b8d1c9'
        body = 'Analisar o fenômeno da pós-verdade - discutindo a fonte.'
        item = {'id': item_id, 'source_id': att.SOURCE_ID, 'uf': 'SE', 'code': 'EM13LP40',
                'text': body, 'positions': [{'stage': 'EM', 'component': 'Língua Portuguesa',
                                             'area': 'Linguagens e suas Tecnologias'}],
                'evidence': [{'source_id': att.SOURCE_ID, 'page': 79, 'excerpt': body,
                              'locator': 'table:0/row:0/cell:1'}]}
        sample = {'item_id': item_id, 'source_id': att.SOURCE_ID, 'uf': 'SE', 'stage': 'EM',
                  'component': 'Língua Portuguesa', 'code': item['code'], 'page': 79,
                  'artifact_sha256': att.SOURCE_PDF_SHA256, 'text_sha256': sha(body.encode()),
                  'literal_text_in_page': False, 'method': 'reviewed-horizontal-line-wrap-spans/1',
                  'actor_type': None, 'actor_id': '/root/uf_closeability_scan'}
        unit = {'label': 'LP p79', 'page_start': 79, 'page_end': 79, 'evidence_page': 79,
                'stratum': 'Linguagens', 'excerpt': 'EM13LP40', 'expected_learning_count': 1,
                'item_ids': [item_id]}
        census = {'stage': 'EM', 'component': 'Linguagens e suas Tecnologias', 'artifact_sha256': att.SOURCE_PDF_SHA256,
                  'independent_of_extraction': True, 'method': 'source census', 'reviewer': 'reviewer',
                  'units': [unit]}
        source = {'id': att.SOURCE_ID, 'sha256': att.SOURCE_PDF_SHA256, 'progressive_census': [census]}
        occurrence = {'occurrence_key': 'SE-EM-p79-EM13LP40-order01',
                      'source': {'physical_pdf_page': 79, 'normalized_code_for_matching': item['code'],
                                 'source_slice_record_id': item_id, 'table_row_cell_locator': 'table:0/row:0/cell:1'},
                      'current_candidate': {'item_id': item_id, 'candidate_object_sha256': canonical_sha(item),
                                            'text_sha256': sample['text_sha256']}}
        report = {'schema': 'curriculos/em-source-first-visual-census/1',
                  'status': 'detached_read_only_evidence_no_acceptance',
                  'scope': {'uf': 'SE', 'stage': 'EM', 'area': 'Linguagens e suas Tecnologias'},
                  'input_hashes': {'source_pdf': {'sha256': att.SOURCE_PDF_SHA256},
                                   'candidate_manifest': {'sha256': att.MANIFEST_SHA256}},
                  'occurrences': [occurrence]}
        report_bytes = json.dumps(report, sort_keys=True).encode()
        (self.root / 'visual-census.json').write_bytes(report_bytes)
        proposal = {'candidate_manifest_sha256': att.MANIFEST_SHA256,
                    'source_pdf_sha256': att.SOURCE_PDF_SHA256, 'item_id': item_id,
                    'postimage_item_sha256': canonical_sha(item)}
        proposal_bytes = json.dumps(proposal, sort_keys=True).encode()
        (self.root / 'proposal.json').write_bytes(proposal_bytes)
        proposal_sha = sha(proposal_bytes)
        review = {'reviewer_id': 'test-item-reviewer', 'reviewed_at': '2026-11-16',
                  'verdict': 'accepted', 'subject_sha256': proposal_sha,
                  'proposal_sha256': proposal_sha, 'item_id': item_id,
                  'postimage_item_sha256': canonical_sha(item)}
        review_bytes = json.dumps(review, sort_keys=True).encode()
        (self.root / 'proposal-review.json').write_bytes(review_bytes)
        record = {'item_id': item_id, 'sample_sha256': canonical_sha(sample), 'item_sha256': canonical_sha(item),
                  'text_sha256': sample['text_sha256'], 'positions_sha256': canonical_sha(item['positions']),
                  'evidence_sha256': canonical_sha(item['evidence']), 'method': sample['method'],
                  'actor_type': sample['actor_type'], 'actor_id': sample['actor_id'], 'page': 79,
                  'literal_text_in_page': False, 'census_sha256': canonical_sha(census),
                  'unit_sha256': canonical_sha(unit),
                  'visual_census': {'path': 'visual-census.json', 'sha256': sha(report_bytes)},
                  'transcription': {'version': 'source-visual-transcription/1',
                                    'text_sha256': sample['text_sha256'], 'item_sha256': canonical_sha(item),
                                    'evidence_sha256': canonical_sha(item['evidence']),
                                    'visual_occurrence_sha256': canonical_sha(occurrence),
                                    'proposal': {'path': 'proposal.json', 'sha256': proposal_sha},
                                    'proposal_sha256': proposal_sha,
                                    'proposal_item_sha256': canonical_sha(item),
                                    'independent_item_review': {
                                        'reviewer_id': 'test-item-reviewer',
                                        'pin': {'path': 'proposal-review.json', 'sha256': sha(review_bytes)},
                                        'postimage_item_sha256': canonical_sha(item)},
                                    'superseded_census_transcription': {
                                        'old_report': {'path': 'old-census.json', 'sha256': 'a' * 64},
                                        'visual_review': {'path': 'p79-review.json', 'sha256': 'b' * 64},
                                        'old_report_sha256': '6cd78111ab31419741dca2b1a1a928f91be89f1c1ecac78af758c1803576dee6',
                                        'visual_report_sha256': '54bf915ebe625111e15e32f8d28076df904b8cb2a675739d041568c5a4a7abdd',
                                        'status': 'superseded_by_current_visual_occurrence',
                                        'superseded_old_text_sha256': att.OLD_P79_BODY_SHA256,
                                        'current_visual_text_sha256': sample['text_sha256']}}}
        old_report = {'schema': 'curriculos/se-source-census-lgg-lp-mat-luna/1',
                      'scope': {'source_id': att.SOURCE_ID, 'source_pdf_sha256': att.SOURCE_PDF_SHA256},
                      'occurrences': [{'occurrence_key': '79|EM13LP40|table:0/row:0/cell:1',
                                       'source': {'body_sha256_utf8': att.OLD_P79_BODY_SHA256}}]}
        old_bytes = json.dumps(old_report, sort_keys=True).encode()
        (self.root / 'old-census.json').write_bytes(old_bytes)
        reconciliation = {'schema': 'curriculos/se-lp40-p79-transcription-review/1',
                          'candidate': {'manifest_sha256': att.MANIFEST_SHA256},
                          'scope': {'item_id': item_id, 'physical_page': 79, 'code': item['code']},
                          'decision': {'printed_punctuation_status':
                                       'resolved_by_existing_independent_visual_evidence',
                                       'current_body_equality': {'sha256_utf8': sample['text_sha256']}},
                          }
        reconciliation_bytes = json.dumps(reconciliation, sort_keys=True).encode()
        (self.root / 'p79-review.json').write_bytes(reconciliation_bytes)
        proof = record['transcription']['superseded_census_transcription']
        proof['old_report']['sha256'] = sha(old_bytes)
        proof['visual_review']['sha256'] = sha(reconciliation_bytes)
        proof['old_report_sha256'] = sha(old_bytes)
        proof['visual_report_sha256'] = sha(reconciliation_bytes)
        proof['reconciliation_review_sha256'] = sha(reconciliation_bytes)
        self.write_sidecar([record])
        with patch.object(att, 'ATTESTATION_PATH', self.attestation_path), \
                patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()), \
                patch.object(att, 'TRUSTED_REVIEWER_IDS', self.trusted_reviewers()), \
                patch.object(att, 'OLD_LP_CENSUS_PATH', 'old-census.json'), \
                patch.object(att, 'OLD_LP_CENSUS_SHA256', sha(old_bytes)), \
                patch.object(att, 'LP40_RECONCILIATION_PATH', 'p79-review.json'), \
                patch.object(att, 'LP40_RECONCILIATION_SHA256', sha(reconciliation_bytes)), \
                patch.object(att, 'VISUAL_CENSUS_PATH', 'visual-census.json'), \
                patch.object(att, 'VISUAL_CENSUS_SHA256', sha(report_bytes)):
            alias = lambda *_: ('EM', 'Linguagens e suas Tecnologias')
            _, transcription, _ = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256, alias)
            self.assertTrue(transcription(item, source, sample))
            changed = dict(sample, text_sha256='0' * 64)
            self.assertFalse(transcription(item, source, changed))
            bad_hash = json.loads(json.dumps(record))
            bad_hash['transcription']['superseded_census_transcription']['superseded_old_text_sha256'] = 'd' * 64
            self.write_sidecar([bad_hash])
            with patch.object(att, 'ATTESTATION_SHA256', self.sidecar_sha()):
                _, transcription, _ = att.make_se_em_sample_reviewers(self.root, att.MANIFEST_SHA256, alias)
                self.assertFalse(transcription(item, source, sample))

    def test_actual_lp_alias_resolves_visual_location_but_missing_manifest_unit_stays_blocked(self):
        root = Path(__file__).resolve().parents[2]
        manifest_path = root / 'data/bundles/em-long-run-se-successor-20261116-r2/snapshot.manifest.json'
        census_path = root / att.VISUAL_CENSUS_PATH
        scope_path = root / 'var/jobs/em-national-20261116-r1/reviews/se-lgg-lp-scope-peer-luna-v1.json'
        manifest_bytes, census_bytes, scope_bytes = (p.read_bytes() for p in
                                                      (manifest_path, census_path, scope_path))
        manifest = json.loads(manifest_bytes)
        source = next(x for x in manifest['sources'] if x.get('id') == att.SOURCE_ID)
        item_id = 'ca:se-curriculo-em:0f56ca960e3c69b8d1c9'
        item_part = next(p for p in manifest['parts'] if p.get('kind') == 'items'
                         and p.get('path') == 'data/bundles/em-long-run-se-successor-20261116-r2/items-rewrite-c8390d3fcd5d0b2f.jsonl.gz')
        item = None
        with gzip.open(root / item_part['path'], 'rt', encoding='utf-8') as stream:
            for line in stream:
                candidate = json.loads(line)
                if candidate.get('id') == item_id:
                    item = candidate
                    break
        self.assertIsNotNone(item)
        sample = next(x for x in manifest['verification']['samples'] if x.get('item_id') == item_id)
        from se_em_language_scope_alias import compile_alias_reviewer
        alias = compile_alias_reviewer(manifest_bytes, census_bytes, scope_bytes)
        self.assertEqual(alias(item, source), ('EM', 'Linguagens e suas Tecnologias'))
        record = {'visual_census': {'path': att.VISUAL_CENSUS_PATH,
                                    'sha256': att.VISUAL_CENSUS_SHA256}}
        occurrence = att._visual_occurrence(root, item, sample, record, 'Linguagens e suas Tecnologias')
        self.assertEqual(occurrence['occurrence_key'], 'SE-EM-p79-EM13LP40-order01')
        census, unit = att._current_census(source, 'EM', 'Linguagens e suas Tecnologias', item)
        self.assertIsNone(census)
        self.assertIsNone(unit)


if __name__ == '__main__':
    unittest.main()
