"""EM MVP policy regressions on tiny isolated fixtures; no corpus or DB."""
import copy
import hashlib
import json
import unittest

import pipeline.tests.test_progressive_em as em_fixtures
from progressive_delivery import inspect_progressive
from progressive_em_canonical import make_canonical_bncc_reviewer, digest_object, text_digest, REVIEW_METHOD
import pymupdf


class EMMVPPolicy(unittest.TestCase):
    def setUp(self):
        self.fixture = em_fixtures.ProgressiveEM()
        self.fixture.setUp()
        self.f = self.fixture.f

    def tearDown(self):
        self.fixture.tearDown()

    def inspect(self, profile='progressive-em', **kwargs):
        return inspect_progressive(self.f.bundle, self.f.inventory, ('SP',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: self.fail('EM must not invoke detailed position proofs'),
            required_stages=('EM',), profile=profile, **kwargs)

    def test_em_accepts_coarse_scope_without_position_proofs(self):
        before = copy.deepcopy(self.f.bundle)
        result = self.inspect()
        self.assertTrue(result['passed'], result['errors'])
        self.assertFalse(result['position_policy']['detailed_position_required'])
        self.assertEqual(self.f.bundle, before)

    def test_obsolete_detailed_position_proof_is_deferred(self):
        self.f.samples[2]['position_attestation'] = {'version': 'old', 'path': 'missing'}
        result = self.inspect()
        self.assertTrue(result['passed'], result['errors'])
        self.assertIn('detailed_position_deferred_for_em_mvp', str(result['pending']))

    def test_legacy_progressive_still_requires_position(self):
        result = inspect_progressive(self.f.bundle, self.f.inventory, ('SP',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: False)
        self.assertFalse(result['passed'])
        self.assertIn('sample_position_unverified', str(result['errors']))
        self.assertNotIn('position_policy', result)

    def test_wrong_source_page_code_hash_or_scope_still_blocks(self):
        for field, value in [('source_id', 'wrong'), ('page', 8), ('code', 'EM13CHS102'),
                             ('artifact_sha256', '0' * 64), ('component', 'wrong')]:
            with self.subTest(field=field):
                previous = copy.deepcopy(self.f.samples[2])
                self.f.samples[2][field] = value
                result = self.inspect()
                self.f.samples[2].clear()
                self.f.samples[2].update(previous)
                self.assertFalse(result['passed'])
                expected = 'sample_item_or_source_missing' if field == 'source_id' else 'sample_anchor_mismatch'
                self.assertIn(expected, str(result['errors']))

    def test_missing_scope_or_source_census_remains_blocking(self):
        self.f.items[2]['positions'] = []
        self.assertFalse(self.inspect()['passed'])
        self.f.items[2]['positions'] = [{'stage': 'EM', 'component': 'Componente'}]
        self.f.inventory[2].pop('progressive_census')
        self.assertFalse(self.inspect()['passed'])

    def test_native_text_accepts_stale_geometry_without_mutation(self):
        self.f.items[2]['evidence'][0]['bbox'] = [-1, -1, -1, -1]
        before = copy.deepcopy(self.f.bundle)
        report = self.fixture.evaluate()
        self.assertTrue(report['passed'], report['checks'])
        self.assertEqual(self.f.bundle, before)
        self.assertFalse(self.f.evaluate()['passed'])

    def test_native_text_requires_the_printed_code(self):
        self.f.items[2]['code'] = 'EM13CHS102'
        self.f.samples[2]['code'] = 'EM13CHS102'
        self.assertFalse(self.fixture.evaluate()['passed'])

    def test_canonical_reuse_is_em_only_and_requires_text_hash(self):
        self.f.samples[2].update(canonical_bncc_reuse={'version': 'fixture'},
                                 literal_text_in_page=False)
        report = self.inspect(canonical_bncc_reviewer=lambda *_: True)
        self.assertTrue(report['passed'], report['errors'])
        self.assertEqual(report['canonical_bncc_reused_samples'], 1)
        self.f.samples[2]['text_sha256'] = '0' * 64
        self.assertIn('sample_text_hash_mismatch', str(self.inspect(
            canonical_bncc_reviewer=lambda *_: True)['errors']))
        with self.assertRaises(ValueError):
            self.inspect(profile='progressive', canonical_bncc_reviewer=lambda *_: True)

    def test_missing_canonical_hash_needs_manifest_bound_deriver(self):
        self.f.samples[2].update(canonical_bncc_reuse={'version': 'fixture'},
                                 literal_text_in_page=False)
        self.f.samples[2].pop('text_sha256')
        result = self.inspect(canonical_bncc_reviewer=lambda *_: True)
        self.assertIn('sample_text_hash_mismatch', str(result['errors']))
        self.f.samples[2]['text_sha256'] = None
        result = self.inspect(canonical_bncc_reviewer=lambda *_: True)
        self.assertIn('sample_text_hash_mismatch', str(result['errors']))

    def test_invalid_explicit_canonical_reuse_cannot_fall_back(self):
        self.f.samples[2]['canonical_bncc_reuse'] = {'version': 'unsupported'}
        result = self.inspect(canonical_bncc_reviewer=lambda *_: False)
        self.assertIn('sample_canonical_bncc_reuse_invalid', str(result['errors']))

    def national_fixture(self, image=False):
        source, item, sample = self.f.sources[2], self.f.items[2], self.f.samples[2]
        code = item['code'] = sample['code'] = 'EM13CHS102'
        for name, body in [('state-current.pdf', '' if image else code + ' ' + item['text']),
                           ('national.pdf', code + ' ' + item['text'])]:
            with pymupdf.open() as pdf:
                pdf.new_page().insert_textbox((20, 20, 570, 800), body)
                pdf.save(self.f.root / name)
        source.update(local_path='state-current.pdf', sha256=hashlib.sha256(
            (self.f.root / 'state-current.pdf').read_bytes()).hexdigest())
        national_source = {**source, 'id': 'br-bncc-2018', 'uf': 'BR', 'local_path': 'national.pdf',
            'sha256': hashlib.sha256((self.f.root / 'national.pdf').read_bytes()).hexdigest(),
            'upstream_commit': 'c' * 40}
        national = {**copy.deepcopy(item), 'id': 'national', 'source_id': national_source['id'], 'uf': 'BR',
            'source_dataset': {'name': 'bncc-dev/bncc-dados', 'commit': 'c' * 40, 'license': 'CC-BY-4.0'}}
        national['evidence'][0]['source_id'] = national_source['id']
        self.f.sources.append(national_source)
        self.f.items.append(national)
        self.f.inventory[2].update(local_path=source['local_path'], sha256=source['sha256'])
        census = self.f.inventory[2]['progressive_census'][0]
        census['artifact_sha256'] = source['sha256']
        census['units'][0]['excerpt'] = code
        item['evidence'][0]['excerpt'] = code
        sample.update(artifact_sha256=source['sha256'], literal_text_in_page=False)
        original_scope_document = self.fixture.scope_document
        def scope_document(bundle_hash):
            document = original_scope_document(bundle_hash)
            document['sources'][0]['scopes'][0]['evidence'][0]['excerpt'] = code
            return document
        self.fixture.scope_document = scope_document
        reviewer = make_canonical_bncc_reviewer(self.f.root, self.f.bundle)
        if image:
            actor = {'actor_id': 'author', 'actor_type': 'automated', 'reviewed_on': '2026-11-17',
                     'rationale': 'Confirmed national learning occurrence in the source.'}
            review = {'schema': 'curriculos/canonical-bncc-occurrence-review/1',
                'publication': self.f.bundle['id'], 'item_id': item['id'], 'item_sha256': digest_object(item),
                'source_id': source['id'], 'artifact_sha256': source['sha256'], 'code': code, 'page': 1,
                'national_item_id': national['id'], 'national_item_sha256': digest_object(national),
                'national_text_sha256': text_digest(national['text']), 'source_dataset_commit': 'c' * 40,
                'occurrence_kind': 'national_learning_body', 'verdict': 'national_learning_occurrence_confirmed',
                'author': actor, 'independent_review': {**actor, 'actor_id': 'peer',
                    'independent_of_extraction': True, 'verdict': 'national_learning_occurrence_confirmed'}}
            raw = json.dumps(review).encode()
            (self.f.root / 'review.json').write_bytes(raw)
            sample['canonical_bncc_reuse'] = {**reviewer._declaration(national, 'c' * 40, REVIEW_METHOD),
                'review': {'path': 'review.json', 'sha256': hashlib.sha256(raw).hexdigest()}}
        return item, sample

    def test_native_canonical_reuse_is_automatic_without_editing_samples(self):
        self.national_fixture()
        before = copy.deepcopy(self.f.bundle)
        result = self.fixture.evaluate()
        self.assertTrue(result['passed'], result['checks'])
        self.assertEqual(result['canonical_bncc_reused_samples'], 1)
        self.assertEqual(self.f.bundle, before)

    def test_reviewed_image_reuse_can_anchor_census_without_ocr(self):
        self.national_fixture(image=True)
        result = self.fixture.evaluate()
        beta = next(check for check in result['checks'] if check['id'] == 'BETA-01/ING-03')
        self.assertEqual(beta['status'], 'passed', beta)
        # The independent national FGB-boundary review has its own image
        # contract; a reviewed occurrence does not approve that boundary.
        self.assertFalse(result['passed'])
        self.assertEqual(result['canonical_bncc_reused_samples'], 1)
        self.f.inventory[2]['progressive_census'][0]['units'][0]['expected_learning_count'] = 2
        beta = next(check for check in self.fixture.evaluate()['checks'] if check['id'] == 'BETA-01/ING-03')
        self.assertEqual(beta['status'], 'failed')

    def test_legacy_ignores_new_metadata_but_cannot_use_nonliteral_reuse(self):
        self.f.samples[2]['canonical_bncc_reuse'] = {'version': 'unknown'}
        self.assertTrue(self.f.evaluate()['passed'])
        self.f.samples[2]['literal_text_in_page'] = False
        self.assertFalse(self.f.evaluate()['passed'])


if __name__ == '__main__':
    unittest.main()
