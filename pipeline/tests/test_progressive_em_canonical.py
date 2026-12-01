"""Small native/image PDF fixtures; no real corpus, DB, build or OCR."""
import copy
import gzip
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import struct
import tempfile
import unittest
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pymupdf
from progressive_em_canonical import (NATIVE_METHOD, REVIEW_METHOD, PORTABLE_REVIEW_METHOD, VERSION,
    COMBINED_PORTABILITY_SCHEMA, _verify_plan_scope, build_combined_metadata_successor_receipt,
    build_metadata_successor_receipt, canonical_bytes, combined_metadata_preflight_projection, digest_object,
    make_canonical_bncc_reviewer, text_digest, validate_combined_metadata_successor_receipt,
    MAT_VISUAL_RENDER_RUN_ID, MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3,
    MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3,
    _validate_render_v3_registration_binding, _validate_render_v3_registration_events)


class CanonicalBncc(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.text = 'Identify historical circumstances and compare different narratives.'
        self.code = 'EM13CHS102'
        self.commit = 'c' * 40
        self.source = self.source_pdf('se', 'SE', self.code + ' ' + self.text)
        self.br = self.source_pdf('br-bncc-2018', 'BR', self.code + ' ' + self.text)
        self.br['upstream_commit'] = self.commit
        self.national = {'id': 'national', 'source_id': self.br['id'], 'uf': 'BR',
                         'kind': 'habilidade', 'code': self.code, 'text': self.text,
                         'positions': [{'stage': 'EM'}],
                         'evidence': [{'source_id': self.br['id'], 'page': 1, 'excerpt': self.text}],
                         'source_dataset': {'name': 'bncc-dev/bncc-dados', 'commit': self.commit,
                                            'license': 'CC-BY-4.0'}}
        self.item = {'id': 'se-skill', 'source_id': 'se', 'uf': 'SE', 'kind': 'habilidade',
                     'code': self.code, 'text': self.text, 'positions': [{'stage': 'EM'}],
                     'evidence': [{'source_id': 'se', 'page': 1, 'section': 'National skills',
                                   'excerpt': self.code}]}
        self.sample = {'item_id': 'se-skill', 'source_id': 'se', 'uf': 'SE', 'stage': 'EM',
                       'code': self.code, 'page': 1, 'artifact_sha256': self.source['sha256'],
                       'literal_text_in_page': False, 'text_sha256': text_digest(self.text)}
        self.bundle = {'id': 'private-fixture', 'sources': [self.source, self.br],
                       'items': [self.item, self.national]}
        self.reviewer = make_canonical_bncc_reviewer(self.root, self.bundle)
        self.proof = self.reviewer.prepare_native_reuse(self.item, self.source, self.sample)
        self.sample['canonical_bncc_reuse'] = self.proof

    def tearDown(self):
        self.temp.cleanup()

    def source_pdf(self, source_id, uf, text):
        path = self.root / f'{source_id}.pdf'
        with pymupdf.open() as document:
            page = document.new_page()
            if text:
                page.insert_textbox((20, 20, 570, 800), text)
            document.save(path)
        return {'id': source_id, 'uf': uf, 'stages': ['EM'], 'local_path': path.name,
                'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

    def test_native_reuse_needs_no_geometry_or_review_and_does_not_mutate(self):
        before = copy.deepcopy((self.bundle, self.sample))
        self.assertEqual(self.proof['method'], NATIVE_METHOD)
        self.assertTrue(self.reviewer(self.item, self.source, self.sample))
        self.assertEqual((self.bundle, self.sample), before)

    def test_body_variants_truncations_and_context_do_not_reuse(self):
        for change in [{'text': self.text[:-10]}, {'text': 'Different local wording.'},
                       {'kind': 'contexto_curricular'}, {'code': self.code + 'SE'},
                       {'code': self.code + '-SE'}, {'code': 'EM13CHS999'}]:
            with self.subTest(change=change):
                item = {**self.item, **change}
                self.assertIsNone(self.reviewer.prepare_native_reuse(item, self.source, self.sample))
                self.assertFalse(self.reviewer(item, self.source, self.sample))

    def test_native_code_and_complete_body_must_be_present(self):
        for text in [self.code, self.text, self.code + '-SE ' + self.text,
                     self.code + '–SE ' + self.text, self.code + '/SE ' + self.text,
                     self.code + '.1 ' + self.text,
                     self.code + ' ' + self.text[:-8]]:
            source = self.source_pdf('se-other', 'SE', text)
            source['id'] = 'se'
            self.bundle['sources'][0] = source
            sample = {**self.sample, 'artifact_sha256': source['sha256']}
            reviewer = make_canonical_bncc_reviewer(self.root, self.bundle)
            self.assertIsNone(reviewer.prepare_native_reuse(self.item, source, sample), text)

    def test_stale_or_forged_declarations_fail(self):
        for key in ['version', 'national_item_id', 'national_item_sha256',
                    'national_text_sha256', 'source_dataset_commit', 'method']:
            with self.subTest(key=key):
                sample = copy.deepcopy(self.sample)
                sample['canonical_bncc_reuse'][key] = 'wrong'
                self.assertFalse(self.reviewer(self.item, self.source, sample))
        for key, value in [('page', 2), ('page', True), ('code', 'EM13CHS101'),
                           ('artifact_sha256', 'f' * 64), ('text_sha256', 'f' * 64),
                           ('literal_text_in_page', True), ('source_id', 'other')]:
            with self.subTest(key=key):
                self.assertFalse(self.reviewer(self.item, self.source, {**self.sample, key: value}))
        missing_hash = copy.deepcopy(self.sample)
        missing_hash.pop('text_sha256')
        self.assertFalse(self.reviewer(self.item, self.source, missing_hash))

    def test_pdf_mutation_invalidates_hash_cache(self):
        self.assertTrue(self.reviewer(self.item, self.source, self.sample))
        with (self.root / self.source['local_path']).open('ab') as stream:
            stream.write(b'changed')
        self.assertFalse(self.reviewer(self.item, self.source, self.sample))

    def test_catalogue_must_be_unambiguous_and_versioned(self):
        for mutation in ('duplicate', 'commit', 'national-text'):
            bundle = copy.deepcopy(self.bundle)
            if mutation == 'duplicate':
                bundle['items'].append({**bundle['items'][1], 'id': 'duplicate-national'})
            elif mutation == 'commit':
                bundle['items'][1]['source_dataset']['commit'] = None
            else:
                bundle['items'][1]['text'] = 'Changed national text.'
            reviewer = make_canonical_bncc_reviewer(self.root, bundle)
            self.assertFalse(reviewer(self.item, self.source, self.sample))

    def test_malformed_dataset_provenance_fails_closed(self):
        for dataset in (None, [], 'invented'):
            self.national['source_dataset'] = dataset
            reviewer = make_canonical_bncc_reviewer(self.root, self.bundle)
            self.assertFalse(reviewer(self.item, self.source, self.sample))

    def test_forged_national_and_local_text_cannot_be_authorized_by_commit_label(self):
        self.national['text'] = 'A forged national learning body.'
        self.item['text'] = self.national['text']
        self.sample['text_sha256'] = text_digest(self.item['text'])
        # Put the forged text in the state PDF, keeping the national PDF intact.
        state = self.source_pdf('forged-state', 'SE', self.code + ' ' + self.item['text'])
        self.source.update(local_path=state['local_path'], sha256=state['sha256'])
        self.sample['artifact_sha256'] = self.source['sha256']
        reviewer = make_canonical_bncc_reviewer(self.root, self.bundle)
        self.assertIsNone(reviewer.prepare_native_reuse(self.item, self.source, self.sample))
        self.assertIsNone(reviewer.prepare_native_proposal(self.item, self.source, self.sample))
        self.proof.update(national_item_sha256=digest_object(self.national),
                          national_text_sha256=text_digest(self.national['text']))
        self.assertFalse(reviewer(self.item, self.source, self.sample))
        reviewed = self.review_sample()
        self.review['national_text_sha256'] = text_digest(self.national['text'])
        self.pin_review()
        self.assertFalse(reviewer(self.item, self.source, reviewed))

    def review_sample(self):
        proof = {**self.proof, 'method': REVIEW_METHOD}
        actor = {'actor_id': 'author', 'actor_type': 'automated',
                 'reviewed_on': '2026-11-17', 'rationale': 'Inspected national learning body in source.'}
        peer = {**actor, 'actor_id': 'independent-peer', 'independent_of_extraction': True,
                'verdict': 'national_learning_occurrence_confirmed'}
        self.review = {'schema': 'curriculos/canonical-bncc-occurrence-review/1',
                       'publication': self.bundle['id'], 'item_id': self.item['id'],
                       'item_sha256': digest_object(self.item), 'source_id': self.source['id'],
                       'artifact_sha256': self.source['sha256'], 'code': self.code, 'page': 1,
                       'national_item_id': self.national['id'],
                       'national_item_sha256': digest_object(self.national),
                       'national_text_sha256': text_digest(self.text), 'source_dataset_commit': self.commit,
                       'occurrence_kind': 'national_learning_body',
                       'verdict': 'national_learning_occurrence_confirmed',
                       'author': actor, 'independent_review': peer}
        self.review_proof = proof
        self.pin_review()
        return {**self.sample, 'canonical_bncc_reuse': proof}

    def pin_review(self):
        data = json.dumps(self.review).encode()
        (self.root / 'review.json').write_bytes(data)
        self.review_proof['review'] = {'path': 'review.json', 'sha256': hashlib.sha256(data).hexdigest()}

    def test_pinned_image_review_needs_no_position_or_full_ocr(self):
        # An image-only/blank-text PDF exercises the reviewed fallback without
        # permitting a native code/text match. Actual lexical judgment is a
        # declared automated/human review, not inferred from the raster hash.
        new_source = self.source_pdf('image', 'SE', '')
        self.source.update(local_path=new_source['local_path'], sha256=new_source['sha256'])
        self.sample['artifact_sha256'] = self.source['sha256']
        self.assertIsNone(self.reviewer.prepare_native_reuse(self.item, self.source, self.sample))
        sample = self.review_sample()
        self.assertTrue(self.reviewer(self.item, self.source, sample))
        for key, value in [('code', 'EM13CHS101'), ('page', 2), ('item_sha256', '0' * 64),
                           ('verdict', 'mere_code_mention'), ('national_text_sha256', '0' * 64)]:
            old = self.review[key]
            self.review[key] = value
            self.pin_review()
            self.assertFalse(self.reviewer(self.item, self.source, sample), key)
            self.review[key] = old
        self.review['independent_review']['actor_id'] = 'author'
        self.pin_review()
        self.assertFalse(self.reviewer(self.item, self.source, sample))

    def test_native_proposal_preserves_original_and_preimage_without_mutation(self):
        self.item['text'] = 'Identify his|torical circumstances: OCR damaged.'
        self.sample['text_sha256'] = text_digest(self.item['text'])
        before = copy.deepcopy((self.item, self.sample))
        proposal = self.reviewer.prepare_native_proposal(self.item, self.source, self.sample)
        self.assertEqual(proposal['status'], 'proposed_not_applied')
        self.assertEqual(proposal['item_preimage_sha256'], digest_object(self.item))
        self.assertEqual(proposal['item']['text'], self.text)
        self.assertEqual(proposal['item']['source_text_before_canonical_reuse'], self.item['text'])
        self.assertEqual((self.item, self.sample), before)
        self.assertTrue(self.reviewer(proposal['item'], self.source, proposal['sample']))
        self.assertFalse(self.reviewer(self.item, self.source, proposal['sample']))

    def test_native_proposal_cannot_replace_a_local_adaptation(self):
        adapted = self.source_pdf('local', 'SE', self.code + ' A local and different learning body.')
        self.source.update(local_path=adapted['local_path'], sha256=adapted['sha256'])
        self.sample['artifact_sha256'] = self.source['sha256']
        self.assertIsNone(self.reviewer.prepare_native_proposal(self.item, self.source, self.sample))

    def _manifest(self, metadata, items, relations):
        item_hash = hashlib.sha256(b''.join(canonical_bytes(row) + b'\n' for row in items)).hexdigest()
        relation_hash = hashlib.sha256(b''.join(canonical_bytes(row) + b'\n' for row in relations)).hexdigest()
        derived = {'id', 'format', 'parts', 'content_identity', 'item_count', 'relation_count', 'source_count'}
        payload = {key: value for key, value in metadata.items() if key not in derived and key != 'created_at'}
        payload.update(items_jsonl_sha256=item_hash, relations_jsonl_sha256=relation_hash,
                       item_count=len(items), relation_count=len(relations))
        identity = digest_object(payload)
        return {**metadata, 'format': 'curriculos-abertos/sharded-v1', 'id': 'ca-' + identity[:20],
                'item_count': len(items), 'relation_count': len(relations),
                'source_count': len(metadata['sources']), 'parts': [],
                'content_identity': {'algorithm': 'common-base-exact-jsonl-sha256/1',
                                     'sha256': identity, 'items_jsonl_sha256': item_hash,
                                     'relations_jsonl_sha256': relation_hash}}

    def test_actual_composer_preflight_metadata_parity_without_candidate_write(self):
        from progressive_em_canonical import _expected_composer_metadata

        (self.root / 'pipeline').mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'ingest.py', self.root / 'pipeline/ingest.py')
        (self.root / 'scripts').mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[2] / 'scripts/compose-common-base.py',
                        self.root / 'scripts/compose-common-base.py')

        composer_path = Path(__file__).resolve().parents[2] / 'scripts/compose-common-base.py'
        spec = importlib.util.spec_from_file_location('canonical_test_composer', composer_path)
        composer_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(composer_module)
        (self.root / 'data/bundles/base').mkdir(parents=True)
        (self.root / 'data/schema').mkdir(parents=True)
        schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', '$defs': {
            'Source': {'type': 'object', 'required': ['id', 'uf', 'stages']},
            'Learning': {'type': 'object', 'required': ['id', 'source_id', 'uf', 'text', 'positions', 'evidence', 'parent_id']},
            'Relation': {'type': 'object', 'required': ['id', 'members', 'evidence']}}}
        schema_raw = canonical_bytes(schema)
        (self.root / 'data/schema/fixture.json').write_bytes(schema_raw)

        old = {key: copy.deepcopy(value) for key, value in self.sample.items()
               if key != 'canonical_bncc_reuse'}
        self.item['parent_id'] = None
        self.national['parent_id'] = None
        items = [self.item, self.national]
        relations = []
        sources = copy.deepcopy(self.bundle['sources'])
        base_meta = {'schema_version': 'fixture/1', 'schema_path': 'data/schema/fixture.json',
                     'schema_sha256': hashlib.sha256(schema_raw).hexdigest(), 'sources': sources,
                     'coverage': [], 'source_reconciliation': [],
                     'verification': {'samples': [old], 'verifier_type': 'automated'}}
        parent = self._manifest(base_meta, items, relations)
        part_raw = b''.join(canonical_bytes(row) + b'\n' for row in items)
        part_compressed = gzip.compress(part_raw, mtime=0)
        part_path = self.root / 'data/bundles/base/items.jsonl.gz'
        part_path.write_bytes(part_compressed)
        parent['parts'] = [{'kind': 'items', 'path': 'data/bundles/base/items.jsonl.gz',
            'sha256': hashlib.sha256(part_compressed).hexdigest(), 'bytes': len(part_compressed),
            'decoded_sha256': hashlib.sha256(part_raw).hexdigest(), 'decoded_bytes': len(part_raw),
            'records': len(items)}]
        parent_path = self.root / 'data/bundles/base/snapshot.manifest.json'
        parent_raw = canonical_bytes(parent) + b'\n'
        parent_path.write_bytes(parent_raw)
        self.bundle['id'] = parent['id']
        self.bundle['sources'] = sources
        self.bundle['verification'] = copy.deepcopy(parent['verification'])
        self.reviewer = make_canonical_bncc_reviewer(self.root, self.bundle)
        self.proof = self.reviewer.prepare_native_reuse(self.item, self.source, self.sample)
        old_review_sample = self.review_sample()
        self.assertTrue(make_canonical_bncc_reviewer(self.root, self.bundle)(
            self.item, self.source, old_review_sample))

        portable_sample = copy.deepcopy(old_review_sample)
        portable_sample['canonical_bncc_reuse']['method'] = PORTABLE_REVIEW_METHOD
        payload_path = self.root / 'replacement.json'
        payload_raw = canonical_bytes([portable_sample])
        payload_path.write_bytes(payload_raw)
        parent_sha = hashlib.sha256(parent_raw).hexdigest()
        output_dir = self.root / 'data/bundles/fixture-output'
        plan = {'version': 1,
                'base': {'path': 'data/bundles/base/snapshot.manifest.json', 'sha256': parent_sha},
                'output_directory': 'data/bundles/fixture-output',
                'created_at': '2026-11-17T00:00:00Z', 'actor_id': 'fixture-composer',
                'sample_replacements': [{'source_id': 'se',
                    'preimage_sha256': digest_object([old]), 'path': payload_path.name,
                    'sha256': hashlib.sha256(payload_raw).hexdigest(),
                    'invalidations': [{'preimage_sha256': digest_object(old),
                                       'reason': 'Added reviewed canonical reuse metadata.'}]}]}
        plan_path = self.root / 'plan.json'
        plan_raw = canonical_bytes(plan); plan_path.write_bytes(plan_raw)
        plan_sha = hashlib.sha256(plan_raw).hexdigest()
        composer = composer_module.Composer(self.root, plan_path)
        preflight = composer.preflight()
        child_path = output_dir / 'snapshot.manifest.json'
        self.assertFalse(child_path.exists(), 'Composer.preflight must not write a candidate manifest')
        expected = _expected_composer_metadata(
            self.root, parent, preflight['manifest'], plan, plan_path.resolve(), plan_sha,
            parent_sha, child_path.resolve())
        actual = {key: value for key, value in preflight['manifest'].items()
                  if key not in {'id', 'format', 'parts', 'content_identity',
                                 'item_count', 'relation_count', 'source_count'}}
        self.assertEqual(actual, expected)
        self.assertEqual(preflight['manifest']['changelog'][0]['description'],
                         'Private union of explicitly pinned reviewed source deltas; historical changelog is retained separately.')
        mutations = {
            'created_at': lambda metadata: metadata.update(created_at='2026-11-18T00:00:00Z'),
            'parent_publication': lambda metadata: metadata.update(parent_publication='ca-unrelated'),
            'parent_content_identity': lambda metadata: metadata.update(parent_content_identity={'sha256': '0' * 64}),
            'national_release_ready': lambda metadata: metadata.update(national_release_ready=True),
            'publication_kind': lambda metadata: metadata.update(publication_kind='accepted'),
            'update_scope': lambda metadata: metadata.update(update_scope={**metadata['update_scope'],
                                                                          'target_source_ids': ['fake-source']}),
            'producer_fingerprint': lambda metadata: metadata.update(producer_fingerprint={'sha256': '0' * 64}),
            'build_context': lambda metadata: metadata.update(build_context={**metadata['build_context'],
                                                                            'new_extraction_performed': True}),
            'changelog': lambda metadata: metadata.update(changelog=[{'type': 'unrelated'}]),
            'coverage_statement': lambda metadata: metadata.update(coverage_statement='ready for acceptance'),
            'common_base_consolidation': lambda metadata: metadata.update(common_base_consolidation={
                **metadata['common_base_consolidation'], 'acceptance': 'accepted'}),
        }
        derived = {'id', 'format', 'parts', 'content_identity',
                   'item_count', 'relation_count', 'source_count'}
        for name, mutate in mutations.items():
            metadata = {key: copy.deepcopy(value) for key, value in preflight['manifest'].items()
                        if key not in derived}
            mutate(metadata)
            altered = self._manifest(metadata, items, relations)
            with self.subTest(derived_metadata=name):
                self.assertNotEqual({key: value for key, value in altered.items() if key not in derived},
                                    expected)

    def test_synthetic_receipt_positive_and_rehashed_target_forgery_negative(self):
        from ingest import stratified_samples
        from progressive_em_canonical import _expected_composer_metadata

        (self.root / 'pipeline').mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[1] / 'ingest.py', self.root / 'pipeline/ingest.py')
        (self.root / 'scripts').mkdir()
        shutil.copyfile(Path(__file__).resolve().parents[2] / 'scripts/compose-common-base.py',
                        self.root / 'scripts/compose-common-base.py')
        output_dir = self.root / 'data/bundles/synthetic-successor'
        output_dir.mkdir(parents=True)
        parent_dir = self.root / 'data/bundles/synthetic-parent'
        parent_dir.mkdir(parents=True)

        old = {key: copy.deepcopy(value) for key, value in self.sample.items()
               if key not in ('canonical_bncc_reuse', 'text_sha256')}
        old['literal_text_in_page'] = True
        items = [copy.deepcopy(self.item), copy.deepcopy(self.national)]
        relations = []
        metadata = {'schema_version': 'fixture/1', 'sources': copy.deepcopy(self.bundle['sources']),
                    'coverage': [], 'source_reconciliation': [],
                    'verification': {'samples': [old], 'verifier_type': 'automated'}}
        parent = self._manifest(metadata, items, relations)
        parent_path = parent_dir / 'snapshot.manifest.json'
        parent_raw = canonical_bytes(parent) + b'\n'; parent_path.write_bytes(parent_raw)
        parent_sha = hashlib.sha256(parent_raw).hexdigest()
        self.bundle['id'] = parent['id']
        old_reviewed = self.review_sample()
        portable = copy.deepcopy(old)
        portable['text_sha256'] = text_digest(self.item['text'])
        portable['literal_text_in_page'] = False
        portable['canonical_bncc_reuse'] = copy.deepcopy(old_reviewed['canonical_bncc_reuse'])
        portable['canonical_bncc_reuse']['method'] = PORTABLE_REVIEW_METHOD
        payload_path = self.root / 'payload.json'
        payload_raw = canonical_bytes([portable]); payload_path.write_bytes(payload_raw)
        plan = {'version': 1,
                'base': {'path': str(parent_path.relative_to(self.root)), 'sha256': parent_sha},
                'output_directory': str(output_dir.relative_to(self.root)),
                'created_at': '2026-11-17T00:00:00Z', 'actor_id': 'synthetic-composer',
                'sample_replacements': [{'source_id': 'se',
                    'preimage_sha256': digest_object([old]), 'path': payload_path.name,
                    'sha256': hashlib.sha256(payload_raw).hexdigest(),
                    'invalidations': [{'preimage_sha256': digest_object(old),
                                       'reason': 'Added reviewed canonical reuse metadata.'}]}]}
        plan_path = self.root / 'plan.json'; plan_raw = canonical_bytes(plan); plan_path.write_bytes(plan_raw)
        plan_sha = hashlib.sha256(plan_raw).hexdigest()
        child_metadata = _expected_composer_metadata(
            self.root, parent, {'verification': {'samples': [portable], 'verifier_type': 'automated'}},
            plan, plan_path.resolve(), plan_sha, parent_sha,
            (output_dir / 'snapshot.manifest.json').resolve())
        child = self._manifest(child_metadata, items, relations)
        child_path = output_dir / 'snapshot.manifest.json'
        child_raw = canonical_bytes(child) + b'\n'; child_path.write_bytes(child_raw)
        child_sha = hashlib.sha256(child_raw).hexdigest()
        replay = {'candidate': {'publication': parent['id'], 'manifest_sha256': parent_sha},
                  'selector': {'method': 'stratified-hash-first-last-v1'},
                  'selector_output': {'selected_ids_all': stratified_samples(items, {}, sources=[])}}
        replay_path = self.root / 'selector-replay.json'
        replay_raw = canonical_bytes(replay); replay_path.write_bytes(replay_raw)
        receipt = build_metadata_successor_receipt(
            self.root, str(parent_path.relative_to(self.root)), parent_sha,
            str(child_path.relative_to(self.root)), child_sha,
            plan_path.name, plan_sha, replay_path.name, hashlib.sha256(replay_raw).hexdigest(),
            ['se-skill'])
        receipt_path = self.root / 'receipt.json'
        receipt_raw = canonical_bytes(receipt); receipt_path.write_bytes(receipt_raw)
        child_bundle = {**child, 'items': items, 'relations': relations}
        reviewer = make_canonical_bncc_reviewer(
            self.root, child_bundle, child_path.resolve(), receipt_path.name,
            hashlib.sha256(receipt_raw).hexdigest(), 'progressive-em')
        self.assertTrue(reviewer.portability_validation['valid'], reviewer.portability_validation['issues'])
        self.assertTrue(reviewer(self.item, self.source, portable))
        bad_text_sample = copy.deepcopy(portable)
        bad_text_sample['text_sha256'] = 'f' * 64
        self.assertFalse(reviewer(self.item, self.source, bad_text_sample))

        forged = copy.deepcopy(receipt)
        forged['targets'][0]['page'] = 2
        forged_raw = canonical_bytes(forged); receipt_path.write_bytes(forged_raw)
        forged_reviewer = make_canonical_bncc_reviewer(
            self.root, child_bundle, child_path.resolve(), receipt_path.name,
            hashlib.sha256(forged_raw).hexdigest(), 'progressive-em')
        self.assertFalse(forged_reviewer.portability_validation['valid'])
        self.assertFalse(forged_reviewer(self.item, self.source, portable))

    def _check_synthetic_plan_scope(self, old, new, duplicate_source=False):
        plan_path = self.root / 'scope-plan.json'
        payload_path = self.root / 'scope-payload.json'
        payload_raw = canonical_bytes([new])
        payload_path.write_bytes(payload_raw)
        parent_sha = 'a' * 64
        replacement = {'source_id': old['source_id'],
                    'preimage_sha256': digest_object([old]), 'path': payload_path.name,
                    'sha256': hashlib.sha256(payload_raw).hexdigest(),
                    'invalidations': [{'preimage_sha256': digest_object(old), 'reason': 'Pinned synthetic sample metadata delta.'}]}
        replacements = [replacement]
        if duplicate_source:
            replacements.append(copy.deepcopy(replacement))
        plan = {'version': 1, 'base': {'path': 'base.json', 'sha256': parent_sha},
                'sample_replacements': replacements}
        plan_raw = canonical_bytes(plan)
        plan_path.write_bytes(plan_raw)
        _verify_plan_scope(self.root, {'path': plan_path.name,
            'sha256': hashlib.sha256(plan_raw).hexdigest()}, (self.root / 'base.json').resolve(), parent_sha,
            {'verification': {'samples': [new]}}, {'verification': {'samples': [old]}},
            {old['item_id']}, {old['item_id']: old}, {new['item_id']: new})

    def test_reviewed_successor_scope_is_exact_and_fail_closed(self):
        old = {key: copy.deepcopy(value) for key, value in self.sample.items()
               if key not in ('canonical_bncc_reuse', 'text_sha256')}
        old['literal_text_in_page'] = True
        portable = copy.deepcopy(old)
        portable.update(text_sha256=text_digest(self.item['text']), literal_text_in_page=False)
        portable['canonical_bncc_reuse'] = {
            'version': VERSION, 'method': PORTABLE_REVIEW_METHOD,
            'national_item_id': self.national['id'],
            'national_item_sha256': digest_object(self.national),
            'national_text_sha256': text_digest(self.national['text']),
            'source_dataset_commit': self.commit,
            'review': {'path': 'review.json', 'sha256': 'd' * 64}}
        self._check_synthetic_plan_scope(old, portable)

        mutations = {
            'bad_text_digest': lambda row: row.update(text_sha256='not-a-sha'),
            'literal_flag_not_transitioned': lambda row: row.update(literal_text_in_page=True),
            'page_changed': lambda row: row.update(page=2),
            'extra_sample_field': lambda row: row.update(unreviewed=True),
            'wrong_method': lambda row: row['canonical_bncc_reuse'].update(method=REVIEW_METHOD),
            'extra_declaration_field': lambda row: row['canonical_bncc_reuse'].update(unreviewed=True),
            'malformed_review_pin': lambda row: row['canonical_bncc_reuse'].update(review={'path': 'review.json', 'sha256': 'bad'}),
            'wrong_version': lambda row: row['canonical_bncc_reuse'].update(version='other/1'),
        }
        for name, mutate in mutations.items():
            with self.subTest(name=name):
                changed = copy.deepcopy(portable)
                mutate(changed)
                with self.assertRaises(ValueError):
                    self._check_synthetic_plan_scope(old, changed)

        # The new route is not available for a predecessor whose literal/hash
        # state differs from the exact legacy preimage contract.
        for name, old_mutation in (
                ('literal_false_preimage', lambda row: row.update(literal_text_in_page=False)),
                ('existing_text_hash', lambda row: row.update(text_sha256=text_digest(self.item['text']))),
                ('existing_canonical_key', lambda row: row.update(canonical_bncc_reuse=None))):
            with self.subTest(name=name):
                changed_old = copy.deepcopy(old)
                old_mutation(changed_old)
                with self.assertRaises(ValueError):
                    self._check_synthetic_plan_scope(changed_old, portable)

    def test_existing_canonical_only_successor_delta_remains_valid(self):
        old = copy.deepcopy(self.sample)
        old.pop('canonical_bncc_reuse')
        new = copy.deepcopy(old)
        new['canonical_bncc_reuse'] = copy.deepcopy(self.proof)
        self._check_synthetic_plan_scope(old, new)

    def test_duplicate_sample_replacement_source_is_rejected(self):
        old = copy.deepcopy(self.sample)
        old.pop('canonical_bncc_reuse')
        new = copy.deepcopy(old)
        new['canonical_bncc_reuse'] = copy.deepcopy(self.proof)
        with self.assertRaisesRegex(ValueError, 'exactly one sample replacement row per source'):
            self._check_synthetic_plan_scope(old, new, duplicate_source=True)


class CombinedCanonicalComposer(unittest.TestCase):
    """Temporary synthetic Composer E2E for versioned combined receipt /2."""
    TARGET = 'ca:go-dcgoem-portal-atual:06c4e5c15498253e4d6d'
    GO_SOURCE = 'go-dcgoem-portal-atual'
    RS_SOURCE = 'rs-rcg-em'
    NATIONAL_SOURCE = 'br-bncc-2018'
    COMPONENT = 'Matemática e suas Tecnologias'
    CODE = 'EM13CHS102'
    TEXT = 'Identify historical circumstances and compare different narratives.'
    COMMIT = 'c' * 40

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        (self.root / 'data/bundles/base').mkdir(parents=True)
        (self.root / 'data/schema').mkdir(parents=True)
        (self.root / 'data/raw').mkdir(parents=True)
        (self.root / 'pipeline').mkdir()
        (self.root / 'scripts').mkdir()
        project_root = Path(__file__).resolve().parents[2]
        shutil.copyfile(project_root / 'data/schema/1.1.0.json', self.root / 'data/schema/1.1.0.json')
        shutil.copyfile(project_root / 'pipeline/ingest.py', self.root / 'pipeline/ingest.py')
        shutil.copyfile(project_root / 'pipeline/progressive_em_canonical.py',
                        self.root / 'pipeline/progressive_em_canonical.py')
        shutil.copyfile(project_root / 'pipeline/progressive_em_workcopy.py',
                        self.root / 'pipeline/progressive_em_workcopy.py')
        shutil.copyfile(project_root / 'pipeline/source_pdf_workspace.py',
                        self.root / 'pipeline/source_pdf_workspace.py')
        for name in ('progressive_census.py', 'progressive_delivery.py', 'release_check.py'):
            shutil.copyfile(project_root / 'pipeline' / name, self.root / 'pipeline' / name)
        shutil.copyfile(project_root / 'pipeline/progressive_em_operation_admission.py',
                        self.root / 'pipeline/progressive_em_operation_admission.py')
        shutil.copyfile(project_root / 'scripts/compose-common-base.py',
                        self.root / 'scripts/compose-common-base.py')
        self.sources = [
            self._source(self.RS_SOURCE, 'RS', ['Matemática e suas Tecnologias'], 195,
                         'SYNTHETIC QUADRO 5 PAGE 191'),
            self._source(self.GO_SOURCE, 'GO', ['Ciências Humanas e Sociais Aplicadas'], 464,
                         self.CODE + ' ' + self.TEXT),
            self._source(self.NATIONAL_SOURCE, 'BR', ['Ciências Humanas e Sociais Aplicadas'], 574,
                         self.CODE + ' ' + self.TEXT),
        ]
        self.sources[2]['upstream_commit'] = self.COMMIT
        self.items = [self._mat_item(i) for i in range(1, 44)]
        self.go_item = {'id': self.TARGET, 'curriculum_id': 'synthetic-go', 'source_id': self.GO_SOURCE,
            'uf': 'GO', 'code': self.CODE, 'text': self.TEXT, 'normalized_text': self.TEXT,
            'editorial_note': None, 'kind': 'habilidade', 'parent_id': None,
            'positions': [{'stage': 'EM', 'component': 'Ciências Humanas e Sociais Aplicadas'}],
            'evidence': [{'source_id': self.GO_SOURCE, 'page': 464, 'excerpt': self.CODE}],
            'extraction_revision': 'fixture/1'}
        self.national = {'id': 'synthetic:bncc:em13chs102', 'curriculum_id': 'synthetic-bncc',
            'source_id': self.NATIONAL_SOURCE, 'uf': 'BR', 'code': self.CODE, 'text': self.TEXT,
            'normalized_text': self.TEXT, 'editorial_note': None, 'kind': 'habilidade', 'parent_id': None,
            'positions': [{'stage': 'EM', 'component': 'Ciências Humanas e Sociais Aplicadas'}],
            'evidence': [{'source_id': self.NATIONAL_SOURCE, 'page': 574, 'excerpt': self.CODE + ' ' + self.TEXT}],
            'extraction_revision': 'fixture/1',
            'source_dataset': {'name': 'bncc-dev/bncc-dados', 'commit': self.COMMIT,
                               'license': 'CC-BY-4.0'}}
        self.items = [*self.items, self.go_item, self.national]
        from ingest import stratified_samples
        self.samples = stratified_samples(self.items, {}, sources=[])
        self.samples = [self._sample_with_source(s) for s in self.samples]
        selected_go = next(s for s in self.samples if s['item_id'] == self.TARGET)
        selected_go['literal_text_in_page'] = True
        self.old_go = copy.deepcopy(selected_go)
        self.parent_path, self.parent, self.parent_sha = self._write_parent()

    def _source(self, source_id, uf, components, page_count, page_text):
        name = source_id + '.pdf'
        path = self.root / 'data/raw' / name
        with pymupdf.open() as document:
            for number in range(page_count):
                page = document.new_page()
                if number + 1 == (191 if uf == 'RS' else (464 if uf == 'GO' else 574)):
                    page.insert_text((72, 72), page_text)
            document.save(path)
        return {'id': source_id, 'uf': uf, 'title': 'Synthetic fixture source',
            'issuer': 'Synthetic fixture only', 'official_url': 'https://example.invalid/source',
            'artifact_url': None, 'local_path': str(path.relative_to(self.root)),
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size,
            'pages': page_count,
            'stages': ['EM'],
            'components': components, 'document_type': 'curriculum', 'normative_parts': [],
            'redistribution': 'fixture only', 'status': 'acquired'}

    def _mat_item(self, number):
        item_id = f'synthetic:rs:mat:{number:03d}'
        page = 191 + (number - 1) % 5
        return {'id': item_id, 'curriculum_id': 'synthetic-rs', 'source_id': self.RS_SOURCE,
            'uf': 'RS', 'code': f'SYN-MAT-{number:03d}', 'text': f'Synthetic mathematics learning {number}.',
            'normalized_text': f'Synthetic mathematics learning {number}.', 'editorial_note': None,
            'kind': 'habilidade', 'parent_id': None,
            'positions': [{'stage': 'EM', 'component': self.COMPONENT}],
            'evidence': [{'source_id': self.RS_SOURCE, 'page': page,
                          'excerpt': f'SYN-MAT-{number:03d}'}], 'extraction_revision': 'fixture/1'}

    def _sample_with_source(self, sample):
        result = {key: value for key, value in sample.items() if key != 'validation_error'}
        source = next(s for s in self.sources if s['id'] == result['source_id'])
        result['artifact_sha256'] = source['sha256']
        return result

    def _write_parent(self):
        import gzip
        rows = b''.join(canonical_bytes(item) + b'\n' for item in self.items)
        compressed = gzip.compress(rows, mtime=0)
        shard = self.root / 'data/bundles/base/items.jsonl.gz'
        shard.write_bytes(compressed)
        part = {'kind': 'items', 'path': 'data/bundles/base/items.jsonl.gz',
            'sha256': hashlib.sha256(compressed).hexdigest(), 'bytes': len(compressed),
            'decoded_sha256': hashlib.sha256(rows).hexdigest(), 'decoded_bytes': len(rows),
            'records': len(self.items)}
        schema_path = self.root / 'data/schema/1.1.0.json'
        schema_sha = hashlib.sha256(schema_path.read_bytes()).hexdigest()
        meta = {'schema_version': '1.1.0', 'schema_path': 'data/schema/1.1.0.json',
            'schema_sha256': schema_sha, 'sources': copy.deepcopy(self.sources),
            'coverage': [], 'source_reconciliation': [], 'verification': {'samples': self.samples},
            'national_release_ready': False}
        payload = {key: value for key, value in meta.items() if key != 'created_at'}
        item_hash = hashlib.sha256(rows).hexdigest()
        relation_hash = hashlib.sha256(b'').hexdigest()
        payload.update(items_jsonl_sha256=item_hash, relations_jsonl_sha256=relation_hash,
                       item_count=len(self.items), relation_count=0)
        identity = digest_object(payload)
        parent = {**meta, 'format': 'curriculos-abertos/sharded-v1',
            'id': 'ca-' + identity[:20], 'item_count': len(self.items), 'relation_count': 0,
            'source_count': len(self.sources), 'parts': [part],
            'content_identity': {'algorithm': 'common-base-exact-jsonl-sha256/1',
                'sha256': identity, 'items_jsonl_sha256': item_hash,
                'relations_jsonl_sha256': relation_hash}}
        parent_path = self.root / 'data/bundles/base/snapshot.manifest.json'
        raw = canonical_bytes(parent) + b'\n'
        parent_path.write_bytes(raw)
        return parent_path, parent, hashlib.sha256(raw).hexdigest()

    def _write_pinned_json(self, relative, value):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(value)
        path.write_bytes(raw)
        return {'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()}

    def _write_plan_and_compose(self, *, stop_after_initial_receipt=False):
        from ingest import stratified_samples
        from source_pdf_workspace import prepare_work_pdf
        from progressive_em_workcopy import build_workcopy_proof, runtime_pin
        work_pdf, _ = prepare_work_pdf(self.root, self.parent_path, self.parent_sha,
                                       self.RS_SOURCE, 'rs-workcopy', purpose='review')
        self.workcopy_ref = build_workcopy_proof(self.root,
            manifest_path=str(self.parent_path.relative_to(self.root)),
            manifest_sha256=self.parent_sha, source_id=self.RS_SOURCE,
            ledger_path='var/jobs/rs-workcopy/retention.json',
            work_pdf_path=str(work_pdf.relative_to(self.root)),
            proof_path='var/jobs/rs-workcopy/source-workcopy-proof.json',
            owner_actor_id='synthetic:workcopy-owner', runtime=runtime_pin(self.root))
        self.workcopy_runtime = runtime_pin(self.root)
        mat_ids = [item['id'] for item in self.items if item['source_id'] == self.RS_SOURCE]
        census = {'stage': 'EM', 'component': self.COMPONENT,
            'artifact_sha256': self.sources[0]['sha256'],
            'method': 'Synthetic independent source census', 'reviewer': 'synthetic:mat-author',
            'independent_of_extraction': True,
            'units': [{'label': 'Quadro 5', 'page_start': 191, 'page_end': 195,
                'evidence_page': 191, 'excerpt': 'SYNTHETIC QUADRO 5 PAGE 191',
                'stratum': 'continuous_table', 'expected_learning_count': 43,
                'item_ids': mat_ids}]}
        visual = {'source_sha256': self.sources[0]['sha256'], 'item_ids_sha256': digest_object(sorted(mat_ids)),
            'record_count': 43, 'independent_of_extraction': True,
            'reviewer': 'synthetic:visual-reviewer', 'pages': [191, 192, 193, 194, 195]}
        visual_pin = self._write_pinned_json('evidence/mat-visual-review.json', visual)
        proposal = self._write_pinned_json('evidence/mat-proposal.json', {
            'source_id': self.RS_SOURCE, 'source_sha256': self.sources[0]['sha256'], 'census': census})
        audit = self._write_pinned_json('evidence/mat-audit.json', {
            'source_sha256': self.sources[0]['sha256'], 'census_sha256': digest_object(census),
            'item_ids_sha256': digest_object(sorted(mat_ids)), 'record_count': 43,
            'independent_of_extraction': True, 'reviewer': 'synthetic:independent-auditor'})
        addendum = self._write_pinned_json('evidence/mat-p195-addendum.json', {
            'source_sha256': self.sources[0]['sha256'], 'item_ids_sha256': digest_object(sorted(mat_ids)),
            'record_count': 43, 'independent_of_extraction': True,
            'reviewer': visual['reviewer'], 'visual_review_report_sha256': visual_pin['sha256'], 'page': 195})
        crosswalk = self._write_pinned_json('evidence/mat-crosswalk.json', {
            'source_id': self.RS_SOURCE, 'source_sha256': self.sources[0]['sha256'],
            'parent_publication': self.parent['id'], 'parent_manifest_sha256': self.parent_sha,
            'item_ids': mat_ids})
        callback = {'source_sha256': self.sources[0]['sha256'], 'page': 191,
            'verified': True, 'excerpt': 'SYNTHETIC QUADRO 5 PAGE 191',
            'workcopy_proof_sha256': self.workcopy_ref['sha256'],
            'anchor_check': 'workcopy-native-text-v1'}
        callback_pin = self._write_pinned_json('evidence/mat-p191-callback.json', callback)
        callback_audit = self._write_pinned_json('evidence/mat-p191-audit.json', {
            'callback_sha256': digest_object(callback), 'independent_review': True,
            'reviewer': 'synthetic:callback-auditor'})

        national_source = self.sources[2]
        national_source['upstream_commit'] = self.COMMIT
        go_source = self.sources[1]
        sample = copy.deepcopy(self.old_go)
        sample['text_sha256'] = text_digest(self.go_item['text'])
        sample['literal_text_in_page'] = False
        review = {'schema': 'curriculos/canonical-bncc-occurrence-review/1',
            'publication': self.parent['id'], 'item_id': self.go_item['id'],
            'item_sha256': digest_object(self.go_item), 'source_id': self.GO_SOURCE,
            'artifact_sha256': go_source['sha256'], 'code': self.CODE, 'page': 464,
            'national_item_id': self.national['id'], 'national_item_sha256': digest_object(self.national),
            'national_text_sha256': text_digest(self.national['text']), 'source_dataset_commit': self.COMMIT,
            'occurrence_kind': 'national_learning_body',
            'verdict': 'national_learning_occurrence_confirmed',
            'author': {'actor_type': 'automated', 'actor_id': 'synthetic:go-author',
                'reviewed_on': '2026-11-18', 'rationale': 'Synthetic fixture only.'},
            'independent_review': {'actor_type': 'automated', 'actor_id': 'synthetic:go-peer',
                'reviewed_on': '2026-11-18', 'rationale': 'Synthetic fixture only.',
                'independent_of_extraction': True,
                'verdict': 'national_learning_occurrence_confirmed'}}
        review_pin = self._write_pinned_json('evidence/go-review.json', review)
        sample['canonical_bncc_reuse'] = {'version': VERSION,
            'method': 'reviewed-national-occurrence-metadata-successor/1',
            'national_item_id': self.national['id'], 'national_item_sha256': digest_object(self.national),
            'national_text_sha256': text_digest(self.national['text']),
            'source_dataset_commit': self.COMMIT, 'review': review_pin}
        new_samples = [sample if row['item_id'] == self.TARGET else copy.deepcopy(row)
                       for row in self.samples]
        samples_pin = self._write_pinned_json('payload/go-samples.json',
            [row for row in new_samples if row['source_id'] == self.GO_SOURCE])
        changed_rs = copy.deepcopy(self.sources[0])
        changed_rs['progressive_census'] = [census]
        rs_pin = self._write_pinned_json('payload/rs-source.json', changed_rs)
        pins = {'mat_proposal': proposal, 'mat_independent_audit': audit,
            'mat_visual_review': visual_pin, 'mat_p195_addendum': addendum,
            'mat_crosswalk': crosswalk, 'mat_p191_callback': callback_pin,
            'mat_p191_audit': callback_audit, 'go_review': review_pin,
            'rs_source_workcopy': self.workcopy_ref}
        retention = self._write_pinned_json('retention.json', {'fixture_only': True})
        plan = {'version': 1, 'base': {'path': str(self.parent_path.relative_to(self.root)),
            'sha256': self.parent_sha}, 'output_directory': 'data/bundles/synthetic-successor',
            'created_at': '2026-11-18T12:00:00Z', 'actor_id': 'synthetic-composer',
            'ancillary_inputs': [], 'ancestors': [], 'execution': {
                'retention_path': retention['path'], 'retention_sha256': retention['sha256'],
                'minimum_free_gib': 20, 'max_output_bytes': 8 * 1024 * 1024},
            'provenance': {'evidence_pins': pins},
            'source_metadata': [{'source_id': self.RS_SOURCE,
                'preimage_sha256': digest_object(self.sources[0]),
                'value_path': rs_pin['path'], 'value_sha256': rs_pin['sha256']}],
            'sample_replacements': [{'source_id': self.GO_SOURCE,
                'preimage_sha256': digest_object([self.old_go]), 'path': samples_pin['path'],
                'sha256': samples_pin['sha256'],
                'invalidations': [{'preimage_sha256': digest_object(self.old_go),
                    'reason': 'Synthetic fixture exact GO p464 canonical metadata transition.'}]}]}
        project_root = Path(__file__).resolve().parents[2]
        for relative in ('pipeline/progressive_em_operation_admission.py',
            'pipeline/progressive_em_canonical.py', 'pipeline/progressive_em_workcopy.py',
            'pipeline/source_pdf_workspace.py', 'pipeline/progressive_census.py',
            'pipeline/progressive_delivery.py', 'pipeline/release_check.py'):
            destination = self.root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project_root / relative, destination)
            plan['ancillary_inputs'].append({'path': relative,
                'sha256': hashlib.sha256(destination.read_bytes()).hexdigest()})
        plan_pin = self._write_pinned_json('plan.json', plan)
        (self.root / 'scripts/compose-common-base.py').chmod(0o444)
        (self.root / 'pipeline/ingest.py').chmod(0o444)
        source_path = Path(__file__).resolve().parents[2] / 'scripts/compose-common-base.py'
        spec = importlib.util.spec_from_file_location('combined_fixture_composer', source_path)
        composer_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(composer_module)
        composer = composer_module.Composer(self.root, self.root / plan_pin['path'])
        result = composer.preflight()
        self.assertEqual(result['report']['metadata_changes'][0]['source_id'], self.RS_SOURCE)
        self.assertEqual(result['report']['sample_replacement_sources'], [self.GO_SOURCE])
        self.assertEqual(result['manifest']['update_scope']['target_source_ids'], [])
        self.assertEqual(result['manifest']['update_scope']['source_metadata_target_ids'], [self.RS_SOURCE])
        self.assertFalse((self.root / plan['output_directory']).exists())
        projection = combined_metadata_preflight_projection(self.root, composer, result)
        replay = {'candidate': {'publication': self.parent['id'], 'manifest_sha256': self.parent_sha},
            'selector': {'method': 'stratified-hash-first-last-v1'},
            'selector_output': {'selected_ids_all': stratified_samples(self.items, {}, sources=[])}}
        replay_pin = self._write_pinned_json('selector-replay.json', replay)
        virtual_manifest = plan['output_directory'] + '/snapshot.manifest.json'
        virtual_preservation = plan['output_directory'] + '/preservation-report.json'
        receipt = build_combined_metadata_successor_receipt(self.root,
            str(self.parent_path.relative_to(self.root)), self.parent_sha,
            virtual_manifest, projection['manifest_sha256'],
            plan_pin['path'], plan_pin['sha256'], replay_pin['path'], replay_pin['sha256'],
            virtual_preservation, projection['preservation_report_sha256'], [self.TARGET],
            preflight_projection=projection)
        if stop_after_initial_receipt:
            return None, None, receipt, None
        receipt_path = self.root / 'evidence/combined-receipt.json'
        receipt_path.parent.mkdir(parents=True, exist_ok=True)
        receipt_raw = canonical_bytes(receipt)
        receipt_path.write_bytes(receipt_raw)
        receipt_pin = {'path': str(receipt_path.relative_to(self.root)),
                       'sha256': hashlib.sha256(receipt_raw).hexdigest()}
        operation = 'private_go_combined_rs_census_canonical_metadata_composition'
        retention_value = {'schema': 'curriculos/progressive-em-private-operation-retention/2',
            'operation': operation, 'state': 'registered', 'owner': 'synthetic-test',
            'owner_uid': os.getuid(), 'owner_actor_id': 'synthetic:workcopy-owner',
            'purpose': 'Synthetic fail-closed Composer fixture only.',
            'output_directory': plan['output_directory'], 'workers': 1,
            'minimum_free_gib': 20, 'max_output_bytes': plan['execution']['max_output_bytes']}
        # The fixture retention is included in the plan, so it cannot also pin the
        # final plan hash without a cycle. The exact entry pins both immutable bytes.
        (self.root / retention['path']).write_bytes(canonical_bytes(retention_value))
        plan['execution']['retention_sha256'] = hashlib.sha256((self.root / retention['path']).read_bytes()).hexdigest()
        plan_pin = self._write_pinned_json('plan.json', plan)
        composer = composer_module.Composer(self.root, self.root / plan_pin['path'])
        result = composer.preflight()
        projection = combined_metadata_preflight_projection(self.root, composer, result)
        # Rebuild receipt against the final plan pin and its recomputed projection.
        receipt = build_combined_metadata_successor_receipt(self.root,
            str(self.parent_path.relative_to(self.root)), self.parent_sha,
            virtual_manifest, projection['manifest_sha256'],
            plan_pin['path'], plan_pin['sha256'], replay_pin['path'], replay_pin['sha256'],
            virtual_preservation, projection['preservation_report_sha256'], [self.TARGET],
            preflight_projection=projection)
        receipt_raw = canonical_bytes(receipt); receipt_path.write_bytes(receipt_raw)
        receipt_pin = {'path': str(receipt_path.relative_to(self.root)),
                       'sha256': hashlib.sha256(receipt_raw).hexdigest()}
        inventory = {'at': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
            'disk': {'passed': True, 'available_bytes': 100 * 1024 ** 3},
            'processes': {'ok': True, 'output': ''}, 'mounts': {'ok': True},
            'docker_inventory': {'ok': True}}
        inventory_pin = self._write_pinned_json('evidence/resource-inventory.json', inventory)
        from progressive_em_operation_admission import (GO_COMBINED_CANONICAL_PATH,
            GO_COMBINED_OPERATION, GO_COMBINED_WORKCOPY_PATH, VALIDATOR_PATH)
        entry = {'schema': 'curriculos/progressive-em-private-operation-entry/2',
            'operation': GO_COMBINED_OPERATION,
            'plan': plan_pin, 'receipt': receipt_pin,
            'validator': {'path': VALIDATOR_PATH,
                          'sha256': hashlib.sha256((self.root / VALIDATOR_PATH).read_bytes()).hexdigest()},
            'canonical_validator': {'path': GO_COMBINED_CANONICAL_PATH,
                          'sha256': hashlib.sha256((self.root / GO_COMBINED_CANONICAL_PATH).read_bytes()).hexdigest()},
            'workcopy_validator': {'path': GO_COMBINED_WORKCOPY_PATH,
                          'sha256': hashlib.sha256((self.root / GO_COMBINED_WORKCOPY_PATH).read_bytes()).hexdigest()},
            'source_workcopy': self.workcopy_ref,
            'source_workcopy_runtime': self.workcopy_runtime,
            'operation_owner_uid': os.getuid(), 'owner_actor_id': 'synthetic:workcopy-owner',
            'parent_manifest': plan['base'],
            'operation_retention': {'path': plan['execution']['retention_path'],
                                    'sha256': plan['execution']['retention_sha256']},
            'resource_inventory': inventory_pin,
            'runtime': {'implementation': sys.implementation.name, 'version': sys.version.split()[0]},
            'output_directory': plan['output_directory'],
            'projected_manifest_sha256': projection['manifest_sha256'],
            'projected_preservation_report_sha256': projection['preservation_report_sha256'],
            'scope': {'profile': 'progressive-em', 'source_metadata_source_ids': [self.RS_SOURCE],
                'sample_replacement_source_ids': [self.GO_SOURCE], 'canonical_target_item_ids': [self.TARGET],
                'delta': 'RS progressive_census initialization plus exact GO p464 canonical reuse'}}
        entry_path = self.root / 'operation-entry.json'
        entry_raw = canonical_bytes(entry); entry_path.write_bytes(entry_raw)
        operation_ref = {'path': str(entry_path.relative_to(self.root)),
                         'sha256': hashlib.sha256(entry_raw).hexdigest()}
        original_disk_usage = composer_module.shutil.disk_usage
        composer_module.shutil.disk_usage = lambda _: type('Disk', (), {'free': 100 * 1024 ** 3})()
        try:
            bad_entry = copy.deepcopy(entry)
            bad_entry['projected_manifest_sha256'] = '0' * 64
            bad_path = self.root / 'bad-operation-entry.json'
            bad_raw = canonical_bytes(bad_entry); bad_path.write_bytes(bad_raw)
            with self.assertRaisesRegex(ValueError, 'projection hashes differ'):
                composer.execute({'path': str(bad_path.relative_to(self.root)),
                                  'sha256': hashlib.sha256(bad_raw).hexdigest()})
            self.assertFalse((self.root / plan['output_directory']).exists())
            composed = composer.execute(operation_ref)
        finally:
            composer_module.shutil.disk_usage = original_disk_usage
        child_manifest_path = self.root / composed['manifest_path']
        child_sha = hashlib.sha256(child_manifest_path.read_bytes()).hexdigest()
        preservation_path = child_manifest_path.parent / 'preservation-report.json'
        preservation_sha = hashlib.sha256(preservation_path.read_bytes()).hexdigest()
        self.assertEqual(child_sha, projection['manifest_sha256'])
        self.assertEqual(preservation_sha, projection['preservation_report_sha256'])
        self.assertEqual(receipt['schema'], COMBINED_PORTABILITY_SCHEMA)
        receipt_path = self.root / 'combined-receipt.json'
        receipt_raw = canonical_bytes(receipt)
        receipt_path.write_bytes(receipt_raw)
        from distribution import read_publication
        child_bundle = read_publication(self.root, child_manifest_path)
        result = validate_combined_metadata_successor_receipt(
            self.root, child_bundle, child_manifest_path, str(receipt_path.relative_to(self.root)),
            hashlib.sha256(receipt_raw).hexdigest())
        self.assertTrue(result['valid'], result['issues'])
        self.assertEqual(set(result['targets']), {self.TARGET, 'source_metadata'})
        self.assertEqual(result['targets']['source_metadata']['record_count'], 43)
        return child_manifest_path, receipt_path, receipt, child_bundle

    def _make_fixture(self):
        from ingest import stratified_samples
        self.assertEqual(len([x for x in self.items if x['source_id'] == self.RS_SOURCE]), 43)
        self.assertTrue(any(s['item_id'] == self.TARGET for s in self.samples))
        return self._write_plan_and_compose()

    def test_real_composer_v2_combined_fixture_positive(self):
        self._make_fixture()

    def test_source_census_predecessor_hash_positive_and_forged_hash_negative(self):
        _, _, receipt, _ = self._write_plan_and_compose(stop_after_initial_receipt=True)
        from progressive_em_canonical import _combined_source_census
        plan = json.loads((self.root / 'plan.json').read_bytes())
        source_pin = plan['source_metadata'][0]
        source_value = json.loads((self.root / source_pin['value_path']).read_bytes())
        child = copy.deepcopy(self.parent)
        child['sources'] = [source_value if row.get('id') == self.RS_SOURCE else row
                            for row in self.parent['sources']]
        workcopy_ref = plan['provenance']['evidence_pins']['rs_source_workcopy']
        valid = _combined_source_census(self.root, self.parent, self.parent_sha, child, plan,
            receipt.get('source_metadata'), self.items, expected_workcopy_ref=workcopy_ref,
            expected_workcopy_runtime=self.workcopy_runtime,
            receipt_schema=COMBINED_PORTABILITY_SCHEMA)
        self.assertEqual(valid[-1]['artifact_sha256'], self.sources[0]['sha256'])

        bad_value = copy.deepcopy(source_value)
        bad_value['progressive_census'][0]['artifact_sha256'] = 'f' * 64
        bad_pin = self._write_pinned_json('evidence/rs-source-forged-census.json', bad_value)
        bad_plan = copy.deepcopy(plan)
        bad_plan['source_metadata'][0]['value_path'] = bad_pin['path']
        bad_plan['source_metadata'][0]['value_sha256'] = bad_pin['sha256']
        bad_child = copy.deepcopy(self.parent)
        bad_child['sources'] = [bad_value if row.get('id') == self.RS_SOURCE else row
                                for row in self.parent['sources']]
        with self.assertRaisesRegex(ValueError, 'Combined census source/scope/provenance mismatch'):
            _combined_source_census(self.root, self.parent, self.parent_sha, bad_child, bad_plan, None,
                self.items, expected_workcopy_ref=workcopy_ref,
                expected_workcopy_runtime=self.workcopy_runtime,
                receipt_schema=COMBINED_PORTABILITY_SCHEMA)

    def test_census_callback_failure_closes_verified_workcopy(self):
        child_path, _, _, child_bundle = self._make_fixture()
        plan = json.loads((self.root / 'plan.json').read_bytes())
        callback_pin = plan['provenance']['evidence_pins']['mat_p191_callback']
        callback_path = self.root / callback_pin['path']
        callback = json.loads(callback_path.read_bytes())
        callback['verified'] = False
        bad_callback_pin = self._write_pinned_json('evidence/mat-p191-callback-bad.json', callback)
        plan['provenance']['evidence_pins']['mat_p191_callback'] = bad_callback_pin
        audit_pin = plan['provenance']['evidence_pins']['mat_p191_audit']
        audit = json.loads((self.root / audit_pin['path']).read_bytes())
        audit['callback_sha256'] = digest_object(callback)
        plan['provenance']['evidence_pins']['mat_p191_audit'] = self._write_pinned_json(
            'evidence/mat-p191-audit-bad.json', audit)

        class TrackingWorkcopy:
            closed = False
            def anchor_matches(self, _source, _unit): return True
            def close(self): self.closed = True

        from unittest.mock import patch
        import progressive_em_canonical as canonical
        workcopy = TrackingWorkcopy()
        child = json.loads(child_path.read_bytes())
        with patch('progressive_em_workcopy.load_verified_workcopy', return_value=workcopy):
            with self.assertRaisesRegex(ValueError, 'MAT p191 callback or its independent audit'):
                canonical._combined_source_census(self.root, self.parent, self.parent_sha,
                    child, plan, None, child_bundle['items'])
        self.assertTrue(workcopy.closed)

    def test_rehashed_unreviewed_successor_fields_are_rejected(self):
        child_path, receipt_path, receipt, bundle = self._make_fixture()
        original = json.loads(child_path.read_bytes())
        for name, mutate in (
                ('national_release_ready', lambda child: child.update(national_release_ready=True)),
                ('verification_extension', lambda child: child['verification'].update(
                    legacy_acceptance={'status': 'green'})),):
            child = copy.deepcopy(original)
            mutate(child)
            derived = {'id', 'format', 'parts', 'content_identity', 'item_count',
                       'relation_count', 'source_count'}
            identity_payload = {key: value for key, value in child.items()
                                if key not in derived and key != 'created_at'}
            identity_payload.update(
                items_jsonl_sha256=child['content_identity']['items_jsonl_sha256'],
                relations_jsonl_sha256=child['content_identity']['relations_jsonl_sha256'],
                item_count=child['item_count'], relation_count=child['relation_count'])
            identity = digest_object(identity_payload)
            child['content_identity']['sha256'] = identity
            child['id'] = 'ca-' + identity[:20]
            raw_child = canonical_bytes(child) + b'\n'
            child_path.write_bytes(raw_child)
            forged = copy.deepcopy(receipt)
            forged['successor'].update(sha256=hashlib.sha256(raw_child).hexdigest(),
                publication=child['id'], content_identity_sha256=identity)
            raw_receipt = canonical_bytes(forged)
            receipt_path.write_bytes(raw_receipt)
            from distribution import read_publication
            forged_bundle = read_publication(self.root, child_path)
            result = validate_combined_metadata_successor_receipt(
                self.root, forged_bundle, child_path, receipt_path,
                hashlib.sha256(raw_receipt).hexdigest())
            with self.subTest(name=name):
                self.assertFalse(result['valid'])
        child_path.write_bytes(canonical_bytes(original) + b'\n')

    def test_version_one_sample_only_contract_stays_disjoint(self):
        self._make_fixture()
        from progressive_em_canonical import _expected_composer_metadata
        plan = {'version': 1, 'base': {'path': 'data/bundles/base/snapshot.manifest.json',
            'sha256': self.parent_sha}, 'output_directory': 'data/bundles/legacy-output',
            'created_at': '2026-11-18T12:00:00Z', 'sample_replacements': [], 'source_metadata': []}
        with self.assertRaises(ValueError):
            _expected_composer_metadata(self.root, self.parent, {'verification': {'samples': self.samples}},
                plan, self.root / 'plan.json', '0' * 64, self.parent_sha)


class RenderBatchV3Registration(unittest.TestCase):
    """Pure contract tests for runner v3's R0 → entry → immutable registration chain."""
    def setUp(self):
        self.initial_ref = {'path': MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3, 'sha256': ''}
        self.entry_ref = {'path': f'var/jobs/{MAT_VISUAL_RENDER_RUN_ID}/operation-entry.json', 'sha256': ''}
        self.registration_ref = {'path': f'var/jobs/{MAT_VISUAL_RENDER_RUN_ID}/registration.json', 'sha256': ''}
        at = '2026-11-19T12:00:00+00:00'
        self.initial = {'schema': 'curriculos/rs-mat-render-retention/3',
            'run_id': MAT_VISUAL_RENDER_RUN_ID, 'owner': {'actor_route': '/root/ac_dep', 'uid': os.getuid()},
            'purpose': 'synthetic', 'started_at': at, 'updated_at': at, 'state': 'admitting',
            'inputs': {}, 'planned_paths': {}, 'budget': {}}
        self.entry = {'schema': 'curriculos/rs-mat-render-operation-entry/2',
            'run_id': MAT_VISUAL_RENDER_RUN_ID, 'owner': self.initial['owner'],
            'manifest': {},
            'source_workcopy_proof': {'path': f'var/jobs/{MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3}/source-workcopy-proof.json',
                                      'sha256': 'a' * 64},
            'workcopy_ledger': {'path': f'var/jobs/{MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3}/retention.json',
                                'sha256': 'b' * 64, 'run_id': MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3,
                                'uid': os.getuid()},
            'canonical_code': {}, 'source': {}, 'admission_profile': {}, 'executor': {},
            'runtime': {}, 'pages': [], 'render_options': {},
            'resources': {'initial_retention': MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3},
            'budget': {}, 'registered_at': at}
        self.initial_raw = canonical_bytes(self.initial)
        self.entry_raw = canonical_bytes(self.entry)
        self.initial_ref['sha256'] = hashlib.sha256(self.initial_raw).hexdigest()
        self.entry_ref['sha256'] = hashlib.sha256(self.entry_raw).hexdigest()
        self.registration = {'schema': 'curriculos/rs-mat-render-registration/3',
            'run_id': MAT_VISUAL_RENDER_RUN_ID, 'initial_retention': self.initial_ref,
            'operation_entry': self.entry_ref, 'registered_at': at}
        self.registration_raw = canonical_bytes(self.registration)
        self.registration_ref['sha256'] = hashlib.sha256(self.registration_raw).hexdigest()

    def test_accepts_closed_chain_with_dynamic_proof_hash_in_entry(self):
        initial, entry, registration = _validate_render_v3_registration_binding(
            self.initial_raw, self.entry_raw, self.registration_raw,
            self.initial_ref, self.entry_ref, self.registration_ref)
        self.assertEqual(initial, self.initial)
        self.assertEqual(entry['source_workcopy_proof']['sha256'], 'a' * 64)
        self.assertEqual(registration['operation_entry'], self.entry_ref)

    def test_active_profile_pin_is_v3_and_legacy_profile_pin_is_preserved(self):
        from progressive_em_canonical import (MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256,
            MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V2, MAT_VISUAL_RENDER_BATCH_SCHEMA_V3)
        self.assertEqual(MAT_VISUAL_RENDER_BATCH_SCHEMA_V3, 'curriculos/rs-mat-page-render-batch/3')
        self.assertEqual(MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256,
            '9e5077ca70119b336844a4916c75ce33e238be9d6684ff7622391e1a951b65bc')
        self.assertEqual(MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V2,
            '0e4af46a44195cb8dffb5c538f07435f1949909ba26628791bc3a967257c8a3c')

    def test_rejects_registration_that_omits_or_substitutes_entry(self):
        for mutate in (
                lambda value: value.pop('operation_entry'),
                lambda value: value.update(operation_entry={'path': self.entry_ref['path'],
                                                             'sha256': 'f' * 64}),
                lambda value: value.update(extra='not allowed')):
            registration = copy.deepcopy(self.registration)
            mutate(registration)
            raw = canonical_bytes(registration)
            ref = {**self.registration_ref, 'sha256': hashlib.sha256(raw).hexdigest()}
            with self.subTest(registration=registration):
                with self.assertRaises(ValueError):
                    _validate_render_v3_registration_binding(
                        self.initial_raw, self.entry_raw, raw,
                        self.initial_ref, self.entry_ref, ref)

    def test_rejects_wrong_run_or_nonmonotonic_registration_times(self):
        initial = copy.deepcopy(self.initial)
        initial['run_id'] = 'foreign-run'
        initial_raw = canonical_bytes(initial)
        initial_ref = {**self.initial_ref, 'sha256': hashlib.sha256(initial_raw).hexdigest()}
        with self.assertRaises(ValueError):
            _validate_render_v3_registration_binding(initial_raw, self.entry_raw,
                self.registration_raw, initial_ref, self.entry_ref, self.registration_ref)
        entry = copy.deepcopy(self.entry)
        entry['registered_at'] = '2026-11-19T11:00:00+00:00'
        entry_raw = canonical_bytes(entry)
        entry_ref = {**self.entry_ref, 'sha256': hashlib.sha256(entry_raw).hexdigest()}
        registration = {**self.registration, 'operation_entry': entry_ref}
        registration_raw = canonical_bytes(registration)
        registration_ref = {**self.registration_ref,
                            'sha256': hashlib.sha256(registration_raw).hexdigest()}
        with self.assertRaises(ValueError):
            _validate_render_v3_registration_binding(self.initial_raw, entry_raw,
                registration_raw, self.initial_ref, entry_ref, registration_ref)

    def test_dynamic_workcopy_refs_are_hash_dynamic_but_path_and_ledger_run_fixed(self):
        for field, mutate in (
                ('proof path', lambda entry: entry['source_workcopy_proof'].update(
                    path='var/jobs/attacker/source-workcopy-proof.json')),
                ('proof hash', lambda entry: entry['source_workcopy_proof'].update(sha256='bad')),
                ('ledger run', lambda entry: entry['workcopy_ledger'].update(
                    run_id='foreign-workcopy-run')),
                ('ledger path', lambda entry: entry['workcopy_ledger'].update(
                    path='var/jobs/foreign-workcopy-run/retention.json'))):
            with self.subTest(field=field):
                entry = copy.deepcopy(self.entry)
                mutate(entry)
                entry_raw = canonical_bytes(entry)
                entry_ref = {**self.entry_ref, 'sha256': hashlib.sha256(entry_raw).hexdigest()}
                registration = {**self.registration, 'operation_entry': entry_ref}
                registration_raw = canonical_bytes(registration)
                registration_ref = {**self.registration_ref,
                                    'sha256': hashlib.sha256(registration_raw).hexdigest()}
                with self.assertRaises(ValueError):
                    _validate_render_v3_registration_binding(self.initial_raw, entry_raw,
                        registration_raw, self.initial_ref, entry_ref, registration_ref)

    def test_journal_prefix_must_pin_all_three_immutable_refs_in_order(self):
        events = [
            {'kind': 'retention-initialized', 'initial_retention_path': self.initial_ref['path'],
             'initial_retention_sha256': self.initial_ref['sha256']},
            {'kind': 'operation-entry-registered', 'operation_entry_path': self.entry_ref['path'],
             'operation_entry_sha256': self.entry_ref['sha256']},
            {'kind': 'registration-registered', 'registration_path': self.registration_ref['path'],
             'registration_sha256': self.registration_ref['sha256'],
             'initial_retention': self.initial_ref, 'operation_entry': self.entry_ref}]
        _validate_render_v3_registration_events(events, self.initial_ref,
                                                self.entry_ref, self.registration_ref)
        events[2]['operation_entry'] = {**self.entry_ref, 'sha256': '0' * 64}
        with self.assertRaises(ValueError):
            _validate_render_v3_registration_events(events, self.initial_ref,
                                                    self.entry_ref, self.registration_ref)


class RenderBatchV3Receipt(unittest.TestCase):
    """Synthetic JSON/PNG receipt fixture; this does not open or render a PDF."""
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        project = Path(__file__).resolve().parents[2]
        for rel in ('pipeline/progressive_em_canonical.py', 'scripts/render-rs-mat-review-batch.py',
                    'pipeline/rs_mat_page_render_admission.json',
                    'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/snapshot.manifest.json'):
            dest = self.root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project / rel, dest)
        self._build_fixture()

    def _write_json(self, rel, value):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = canonical_bytes(value)
        path.write_bytes(raw)
        return {'path': rel, 'sha256': hashlib.sha256(raw).hexdigest()}

    @staticmethod
    def _chunk(kind, payload):
        return (struct.pack('>I', len(payload)) + kind + payload
                + struct.pack('>I', zlib.crc32(kind + payload) & 0xffffffff))

    def _png(self):
        scanline = b'\x00' + bytes(9)
        raw = b'\x89PNG\r\n\x1a\n'
        raw += self._chunk(b'IHDR', struct.pack('>IIBBBBB', 3, 3, 8, 2, 0, 0, 0))
        raw += self._chunk(b'pHYs', struct.pack('>IIB', 7087, 7087, 1))
        raw += self._chunk(b'IDAT', zlib.compress(scanline * 3))
        raw += self._chunk(b'IEND', b'')
        return raw

    def _build_fixture(self):
        from progressive_em_canonical import (MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH,
            MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V3, MAT_VISUAL_RENDER_EXECUTOR_PATH,
            MAT_VISUAL_RENDER_RUN_ID, MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3,
            MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3, MAT_VISUAL_REVIEW_PAGES,
            MAT_VISUAL_RENDER_MANIFEST_PATH_V3, MAT_VISUAL_RENDER_MANIFEST_SHA256_V3,
            _file_digest, _validate_render_batch_v3)
        from progressive_em_canonical import _strict_pinned_json

        manifest_path = self.root / MAT_VISUAL_RENDER_MANIFEST_PATH_V3
        manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        self.assertEqual(manifest_sha, MAT_VISUAL_RENDER_MANIFEST_SHA256_V3)
        manifest = json.loads(manifest_path.read_bytes())
        source = next(row for row in manifest['sources'] if row['id'] == 'rs-rcg-em')
        source_sha = source['sha256']
        manifest_ref = {'path': MAT_VISUAL_RENDER_MANIFEST_PATH_V3, 'sha256': manifest_sha}
        profile_ref = {'path': MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH,
                       'sha256': MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256_V3}
        _, _, profile = _strict_pinned_json(self.root, profile_ref, 'profile')
        runner_sha = _file_digest(self.root / MAT_VISUAL_RENDER_EXECUTOR_PATH)
        self.assertEqual(runner_sha, profile['executor_sha256'])
        executor_ref = {'path': MAT_VISUAL_RENDER_EXECUTOR_PATH, 'sha256': runner_sha}
        canonical_path = 'pipeline/progressive_em_canonical.py'
        canonical_sha = _file_digest(self.root / canonical_path)
        canonical_ref = {'path': canonical_path, 'sha256': canonical_sha}
        owner = {'actor_route': '/root/ac_dep', 'uid': os.getuid()}
        run = MAT_VISUAL_RENDER_RUN_ID
        prefix = f'var/jobs/{run}/'
        work_job = MAT_VISUAL_RENDER_WORKCOPY_JOB_ID_V3
        work_prefix = f'var/jobs/{work_job}/'
        Path(self.root / work_prefix).mkdir(parents=True, exist_ok=True)
        ledger_ref_base = {'path': work_prefix + 'retention.json',
                           'run_id': work_job, 'uid': os.getuid()}
        ledger_pin = self._write_json(ledger_ref_base['path'], {'synthetic': True})
        workcopy_ledger_ref = {**ledger_ref_base, 'sha256': ledger_pin['sha256']}
        module_hashes = {'pipeline/source_pdf_workspace.py': '1' * 64,
            'pipeline/progressive_em_workcopy.py': '2' * 64,
            canonical_path: canonical_sha, 'pipeline/progressive_census.py': '3' * 64,
            'pipeline/progressive_delivery.py': '4' * 64, 'pipeline/release_check.py': '5' * 64}
        pdf_meta = {'path': work_prefix + 'source-work.pdf', 'sha256': source_sha,
                    'bytes': source['bytes'], 'dev': 10, 'ino': 11, 'uid': os.getuid(), 'nlink': 1}
        workcopy_proof = {'schema': 'curriculos/source-pdf-workcopy-proof/1',
            'manifest': {**manifest_ref, 'publication': manifest['id']},
            'source': {'id': source['id'], 'uf': source['uf'], 'stages': source['stages'],
                'sha256': source_sha, 'bytes': source['bytes'], 'page_count': source['pages'],
                'declared_local_path': source['local_path']},
            'workcopy': pdf_meta, 'workspace_ledger': workcopy_ledger_ref,
            'owner': {'owner_actor_id': 'synthetic:workcopy-owner', 'owner_uid': os.getuid()},
            'runtime': {'python_implementation': 'cpython', 'python_version': '3.11.15',
                'pymupdf_version': '1.26.7', 'module_sha256': module_hashes},
            'anchor_policy': {'physical_pages': list(MAT_VISUAL_REVIEW_PAGES),
                              'normalizer': 'whitespace-slash-casefold-v1'}}
        workcopy_ref = self._write_json(work_prefix + 'source-workcopy-proof.json', workcopy_proof)
        proof_stat = (self.root / workcopy_ref['path']).stat()
        ledger_stat = (self.root / workcopy_ledger_ref['path']).stat()
        identity = lambda st: {'dev': st.st_dev, 'ino': st.st_ino, 'uid': st.st_uid,
            'nlink': st.st_nlink, 'bytes': st.st_size, 'mtime_ns': st.st_mtime_ns}
        workcopy = workcopy_proof
        proof_source = {'source_id': source['id'], 'protected_sha256': source_sha,
            'workcopy_path': pdf_meta['path'], 'workcopy_sha256': source_sha,
            'page_count': source['pages']}
        options = {'dpi': 180, 'matrix': [2.5, 0, 0, 2.5, 0, 0],
            'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation',
            'colorspace': 'RGB', 'alpha': False}
        budget = {'minimum_free_bytes': 20 * 1024**3 + 1610612736 + 8 * 1024**2,
            'estimated_peak_additional_bytes': 1610612736,
            'max_output_bytes': 8 * 1024**2, 'max_workers': 1}
        resources = {'run_directory': f'var/jobs/{run}', 'registration': prefix + 'registration.json',
            'initial_retention': MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3,
            'retention': prefix + 'retention.json', 'operation_entry': prefix + 'operation-entry.json',
            'event_journal': prefix + 'render-events.jsonl', 'inventory_before': prefix + 'inventory-before.json',
            'inventory_after': prefix + 'inventory-after.json', 'output_directory': prefix + 'renders-180dpi',
            'render_proof': prefix + 'render-provenance.json'}
        inputs = {'manifest': manifest_ref, 'source_workcopy_proof': workcopy_ref,
            'workcopy_ledger': workcopy_ledger_ref, 'admission_profile': profile_ref,
            'executor': executor_ref, 'canonical_code': canonical_ref}
        t0 = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc)
        stamp = lambda seconds: (t0 + timedelta(seconds=seconds)).isoformat()
        Path(self.root / 'var/jobs').mkdir(parents=True, exist_ok=True)
        Path(self.root / 'var/jobs' / run).mkdir(parents=True, exist_ok=True)
        initial_ref_path = MAT_VISUAL_RENDER_INITIAL_RETENTION_PATH_V3
        initial = {'schema': 'curriculos/rs-mat-render-retention/3', 'run_id': run,
            'owner': owner, 'purpose': 'Render only pinned RS MAT physical pages 191–195 for independent visual review.',
            'started_at': stamp(0), 'updated_at': stamp(0), 'state': 'admitting', 'inputs': inputs,
            'planned_paths': {'operation_entry': resources['operation_entry'],
                'initial_retention': initial_ref_path, 'preflight_failure': f'var/jobs/{run}.retention-failure.json',
                'event_journal': resources['event_journal'], 'inventory_before': resources['inventory_before'],
                'inventory_after': resources['inventory_after'], 'render_proof': resources['render_proof'],
                'outputs': [f'{prefix}renders-180dpi/page-{p}.png' for p in MAT_VISUAL_REVIEW_PAGES]},
            'budget': budget}
        initial_ref = self._write_json(initial_ref_path, initial)
        entry = {'schema': 'curriculos/rs-mat-render-operation-entry/2', 'run_id': run,
            'owner': owner, 'manifest': manifest_ref, 'source_workcopy_proof': workcopy_ref,
            'workcopy_ledger': workcopy_ledger_ref, 'canonical_code': canonical_ref,
            'source': proof_source, 'admission_profile': profile_ref, 'executor': executor_ref,
            'runtime': profile['runtime'], 'pages': list(MAT_VISUAL_REVIEW_PAGES),
            'render_options': options, 'resources': resources, 'budget': budget,
            'registered_at': stamp(1)}
        entry_ref = self._write_json(resources['operation_entry'], entry)
        registration = {'schema': 'curriculos/rs-mat-render-registration/3', 'run_id': run,
            'initial_retention': initial_ref, 'operation_entry': entry_ref, 'registered_at': stamp(2)}
        registration_ref = self._write_json(resources['registration'], registration)
        rows = []
        for page in MAT_VISUAL_REVIEW_PAGES:
            rel = f'{prefix}renders-180dpi/page-{page}.png'
            raw = self._png()
            image_path = self.root / rel
            image_path.parent.mkdir(parents=True, exist_ok=True)
            image_path.write_bytes(raw)
            rows.append({'page': page, 'path': rel, 'sha256': hashlib.sha256(raw).hexdigest(),
                'bytes': len(raw), 'width': 3, 'height': 3, 'rotation': 0,
                'page_rect_points': [0, 0, 1, 1], 'matrix': [2.5, 0, 0, 2.5, 0, 0],
                'pHYs': {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}})
        normalized = [dict(row) for row in rows]
        process = {'host': 'synthetic', 'pid': 123, 'start': 'synthetic-start'}
        lock_identity = {'dev': 1, 'ino': 2, 'uid': os.getuid(), 'gid': os.getgid(),
                         'mode': 0o100600, 'nlink': 1}
        before_inv = {'disk': {'passed': True, 'available_bytes': budget['minimum_free_bytes']},
            'processes': {'ok': True}, 'mounts': {'ok': True}, 'docker_disk': {'ok': True},
            'docker_inventory': {'ok': True}, 'var_subdirectories': {'ok': True}}
        inv_before_ref = self._write_json(resources['inventory_before'], before_inv)
        inv_after_ref = self._write_json(resources['inventory_after'], before_inv)
        events = [
            {'kind': 'retention-initialized', 'at': stamp(0.5), 'initial_retention_path': initial_ref['path'],
             'initial_retention_sha256': initial_ref['sha256']},
            {'kind': 'operation-entry-registered', 'at': stamp(1.5), 'operation_entry_path': entry_ref['path'],
             'operation_entry_sha256': entry_ref['sha256']},
            {'kind': 'registration-registered', 'at': stamp(2.5), 'registration_path': registration_ref['path'],
             'registration_sha256': registration_ref['sha256'], 'initial_retention': initial_ref,
             'operation_entry': entry_ref},
            {'kind': 'lock-acquired', 'at': stamp(3), 'lock_path': 'var/jobs/.rs-source-replacement.workspace.lock',
             'lock_identity': lock_identity, 'process': process},
            {'kind': 'consumer-code-verified', 'at': stamp(3.5), 'path': canonical_ref['path'],
             'sha256': canonical_ref['sha256']},
            {'kind': 'workcopy-evidence-verified', 'at': stamp(4), 'source_workcopy_proof': workcopy_ref,
             'workcopy_ledger': workcopy_ledger_ref, 'proof_identity': identity(proof_stat),
             'ledger_identity': identity(ledger_stat)},
            {'kind': 'inventory-before-recorded', 'at': stamp(4.5), 'inventory': inv_before_ref,
             'free_bytes': budget['minimum_free_bytes']},
            {'kind': 'workcopy-fd-opened', 'at': stamp(5), 'path': pdf_meta['path'], 'dev': pdf_meta['dev'],
             'ino': pdf_meta['ino'], 'uid': pdf_meta['uid'], 'nlink': pdf_meta['nlink'], 'bytes': pdf_meta['bytes']},
            {'kind': 'workcopy-fd-verified', 'at': stamp(5.5), 'sha256': source_sha, 'bytes': pdf_meta['bytes'],
             'dev': pdf_meta['dev'], 'ino': pdf_meta['ino'], 'uid': pdf_meta['uid'], 'nlink': pdf_meta['nlink']},
            {'kind': 'runtime-verified', 'at': stamp(6), 'runtime': profile['runtime']},
            {'kind': 'document-opened', 'at': stamp(6.5), 'page_count': source['pages'], 'source_sha256': source_sha},
        ]
        for index, row in enumerate(rows, start=7):
            events.append({'kind': 'page-rendered', 'at': stamp(index), **row})
        events += [
            {'kind': 'workcopy-fd-reverified', 'at': stamp(12), 'sha256': source_sha,
             'bytes': pdf_meta['bytes'], 'dev': pdf_meta['dev'], 'ino': pdf_meta['ino'], 'mtime_ns': 1},
            {'kind': 'workcopy-evidence-reverified', 'at': stamp(13), 'source_workcopy_proof': workcopy_ref,
             'workcopy_ledger': workcopy_ledger_ref, 'proof_identity': identity(proof_stat),
             'ledger_identity': identity(ledger_stat)},
            {'kind': 'inventory-after-recorded', 'at': stamp(14), 'inventory': inv_after_ref,
             'free_bytes': budget['minimum_free_bytes']},
            {'kind': 'lock-released', 'at': stamp(15), 'lock_path': 'var/jobs/.rs-source-replacement.workspace.lock',
             'lock_identity': lock_identity, 'process': process},
        ]
        completed = {'kind': 'completed', 'at': stamp(16), 'outputs': rows,
            'total_output_bytes': sum(row['bytes'] for row in rows),
            'workcopy_sha256_after': source_sha, 'retention_final_state': 'completed_retained'}
        events.append(completed)
        chain = []
        previous = None
        for seq, event in enumerate(events, start=1):
            body = {'sequence': seq, 'previous_event_sha256': previous, 'event': event}
            event_sha = hashlib.sha256(canonical_bytes(body)).hexdigest()
            chain.append({**body, 'event_sha256': event_sha})
            previous = event_sha
        journal_raw = b''.join(canonical_bytes(row) + b'\n' for row in chain)
        journal_path = self.root / resources['event_journal']
        journal_path.write_bytes(journal_raw)
        journal_ref = {'path': resources['event_journal'], 'sha256': hashlib.sha256(journal_raw).hexdigest()}
        terminal_sha = chain[-1]['event_sha256']
        retention = {'schema': 'curriculos/rs-mat-render-retention/3', 'run_id': run,
            'owner': owner, 'purpose': initial['purpose'], 'started_at': initial['started_at'],
            'updated_at': stamp(17), 'state': 'completed_retained', 'inputs': inputs,
            'registration': registration_ref, 'initial_retention': initial_ref,
            'operation_entry': entry_ref, 'event_journal': journal_ref,
            'inventory_before': inv_before_ref, 'inventory_after': inv_after_ref,
            'output_paths': [row['path'] for row in rows], 'terminal_event_sha256': terminal_sha,
            'budget': budget}
        retention_ref = self._write_json(resources['retention'], retention)
        receipt = {'schema': 'curriculos/rs-mat-page-render-batch/3', 'status': 'completed',
            'operation_entry': entry_ref, 'retention': retention_ref, 'event_journal': journal_ref,
            'executor_approval': profile_ref, 'source_workcopy_proof': workcopy_ref,
            'source': proof_source,
            'renderer': {'name': 'PyMuPDF', 'version': '1.26.7', 'python_implementation': 'cpython',
                'python_version': '3.11.15', 'renderer_code': executor_ref,
                'dpi': 180, 'colorspace': 'RGB', 'alpha': False},
            'options': options, 'outputs': rows}
        self.v3_args = (self.root, {'path': prefix + 'render-provenance.json', 'sha256': 'a' * 64},
                        receipt, workcopy_ref, source, workcopy, normalized)
        _validate_render_batch_v3(*self.v3_args)

    def test_complete_synthetic_receipt_v3_is_accepted_and_substitution_rejected(self):
        from progressive_em_canonical import _validate_render_batch_v3
        root, visual_ref, receipt, workcopy_ref, source, workcopy, normalized = self.v3_args
        registration_path = root / f'var/jobs/{MAT_VISUAL_RENDER_RUN_ID}/registration.json'
        registration = json.loads(registration_path.read_bytes())
        registration['operation_entry']['sha256'] = 'f' * 64
        registration_path.write_bytes(canonical_bytes(registration))
        with self.assertRaises(ValueError):
            _validate_render_batch_v3(root, visual_ref, receipt, workcopy_ref,
                                      source, workcopy, normalized)

    def test_dynamic_proof_path_cannot_be_selected_by_caller(self):
        from progressive_em_canonical import _validate_render_batch_v3
        root, visual_ref, receipt, workcopy_ref, source, workcopy, normalized = self.v3_args
        forged_ref = {'path': 'var/jobs/foreign/source-workcopy-proof.json',
                      'sha256': workcopy_ref['sha256']}
        with self.assertRaisesRegex(ValueError, 'dynamic workcopy reference mismatch'):
            _validate_render_batch_v3(root, visual_ref, receipt, forged_ref,
                                      source, workcopy, normalized)


if __name__ == '__main__':
    unittest.main()
