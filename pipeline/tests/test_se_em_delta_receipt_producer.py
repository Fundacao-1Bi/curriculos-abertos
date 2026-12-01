"""Small adversarial fixtures; no corpus, receipt, DB or compositor allocated."""
import copy
import hashlib
import json
import unittest
from unittest.mock import patch
from pathlib import Path

import se_em_delta_receipt_producer as producer
from distribution import canonical


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


class SeEmPortabilityTests(unittest.TestCase):
    def fixture(self):
        old = {'id': producer.HISTORICAL_BASE_ID, 'parts': [{'sha256': 'shard'}],
               'item_count': 2, 'relation_count': 0, 'source_count': 2,
               'sources': [{'id': producer.TARGET, 'sha256': 'same'},
                           {'id': 'pb-pcem', **{key: 'old' for key in
                            ('error','collected_at','sha256','pdf_pages','acquisition_provenance','local_path','bytes','attempts','status')}}]}
        old['content_identity'] = {'algorithm': 'common-base-exact-jsonl-sha256/1',
            'items_jsonl_sha256': 'same-items', 'relations_jsonl_sha256': 'same-relations',
            'sha256': '072b72d738a73f0c9603ea9ed538e6b7839db590613ef254b88062cfd3d95d05'}
        new = copy.deepcopy(old)
        new['content_identity']['sha256'] = '455a4b3925bcfb29edb3abd4dc301c4cbdf5e324b5968fc3b8876db7f67475dd'
        new['id'] = producer.BASE_ID
        for key in set(new['sources'][1]) - {'id'}:
            new['sources'][1][key] = 'new'
        package = {'base': {'publication': producer.HISTORICAL_BASE_ID, 'manifest': {
            'path': producer.HISTORICAL_BASE_PATH, 'sha256': producer.HISTORICAL_BASE_SHA}}}
        return old, new, package

    def test_only_reviewed_pb_acquisition_succeeds(self):
        old, new, package = self.fixture()
        proof = producer.verify_portability(old, new, package)
        self.assertEqual(proof['only_source_metadata_delta'], ['pb-pcem'])
        self.assertFalse(proof['historical_acceptance_transferred'])

    def test_shard_source_sample_or_historical_pin_drift_refused(self):
        for change in ('parts', 'target', 'verification', 'pb_scope', 'pin', 'collection', 'global_digest'):
            old, new, package = self.fixture()
            if change == 'parts': new['parts'][0]['sha256'] = 'changed'
            if change == 'target': new['sources'][0]['sha256'] = 'changed'
            if change == 'verification': new['verification'] = {'samples': []}
            if change == 'pb_scope': new['sources'][1]['stages'] = ['EM']
            if change == 'collection': new['content_identity']['items_jsonl_sha256'] = 'changed'
            if change == 'global_digest': new['content_identity']['sha256'] = old['content_identity']['sha256']
            if change == 'pin': package['base']['manifest']['sha256'] = 'changed'
            with self.subTest(change=change), self.assertRaises(ValueError):
                producer.verify_portability(old, new, package)


class SeEmPatchTests(unittest.TestCase):
    def setUp(self):
        codes = ['EM13CHS601','EM13CHS606','EM13CNT101','EM13CNT310','EM13LGG604',
                 'EM13CNT309','EM13MAT201','EM13MAT313','EM13MAT314','EM13MAT101','EM13MAT511']
        names = ['Ciências Humanas e Sociais Aplicadas']*2 + ['Ciências da Natureza e suas Tecnologias']*2 + [
            'Linguagens e suas Tecnologias (EM)', 'Ciências da Natureza e suas Tecnologias (EM13CNT309 position/evidence)'] + [
            'Matemática (three semester-position proposals)']*3 + ['Matemática (two remaining selector postimages)']*2
        self.items = [{'id': code, 'code': code, 'source_id': producer.TARGET,
                       'text': 'before', 'parent_id': 'retained'} for code in codes]
        self.items.append({'id': 'other', 'source_id': 'other-source', 'text': 'retained'})
        rows = []
        for name in dict.fromkeys(names):
            rows.append({'component': name, 'patch_count': names.count(name),
                         'independent_review': {'path': 'peer.json', 'sha256': 'pinned'}})
        patches = []
        for item in self.items[:-1]:
            updated = {**item, 'text': 'after'}
            patches.append({'item_id': item['id'], 'code': item['code'], 'changed_fields': ['text'],
                            'preimage_sha256': digest(item), 'postimage_sha256': digest(updated),
                            'fields': {'text': {'before': 'before', 'after': 'after'}}})
        self.package = {'schema': 'curriculos/se-em-source-delta-accumulator-partial/1',
                        'status': 'partial_source_deltas_accumulated_detached_not_receipt_or_scope_acceptance',
                        'mutation_performed': False, 'patch_count': 11, 'patches': patches,
                        'source': {'id': producer.TARGET, 'sha256': '91fb4796d01e14370b67d0ca11b7069438a4127ff9c13c068ed2a6f65c3cb69b'},
                        'component_drafts': rows}
        self.review = {'status': 'pass_with_limits', 'mutation_performed': False,
                       'input': {'path': producer.PACKAGE_PATH, 'sha256': producer.PACKAGE_SHA, 'bytes': 209901},
                       'pin_chain': dict.fromkeys(('v9_supersedes_exact_v8','all_existing_v8_inputs_preserved',
                        'new_postimage_author_visual_and_independent_review_pins_match','all_component_draft_review_and_input_pins_match'), True),
                       'structural_checks': {**dict.fromkeys(('v8_base_and_source_preserved',
                        'v8_first_nine_patch_objects_preserved_exactly','v8_prior_inputs_preserved',
                        'two_new_selector_ids_disjoint_from_prior_nine'), True), 'candidate_shard_write': False,
                        'mutation_performed': False, 'patch_count_and_records': 11, 'unique_patch_ids': 11}}

    def apply(self):
        with patch.object(producer, '_pinned_file', return_value=b'{"status":"pass_with_limits"}'):
            return producer._apply_patches(Path('.'), self.items, self.package, self.review)

    def test_exact_patches_preserve_foreign_items_and_unmodified_fields(self):
        before = copy.deepcopy(self.items)
        self.assertEqual(len(self.apply()), 11)
        self.assertEqual(self.items[-1], before[-1])
        for item in self.items[:-1]:
            self.assertEqual(item['text'], 'after')
            self.assertEqual(item['parent_id'], 'retained')

    def test_late_preimage_failure_is_atomic(self):
        before = copy.deepcopy(self.items)
        self.package['patches'][-1]['preimage_sha256'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'preimage'):
            self.apply()
        self.assertEqual(self.items, before)

    def test_parent_or_identity_change_refused_even_with_repinned_postimage(self):
        row = self.package['patches'][0]
        row['changed_fields'].append('parent_id')
        row['fields']['parent_id'] = {'before': 'retained', 'after': None}
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            self.apply()

    def test_duplicate_id_or_stale_peer_refused(self):
        self.package['patches'][-1] = self.package['patches'][0]
        with self.assertRaises(ValueError): self.apply()
        self.setUp()
        self.review['input']['sha256'] = 'stale'
        with self.assertRaises(ValueError): self.apply()

    def test_explicit_field_tamper_cannot_use_same_whole_item_hash(self):
        self.package['patches'][0]['fields']['text']['after_sha256'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'Field hash mismatch'):
            self.apply()


if __name__ == '__main__':
    unittest.main()

class SeEmScopedStreamTests(unittest.TestCase):
    def fixture(self, root):
        import gzip
        items = [{'id': 'target-child', 'source_id': producer.TARGET, 'parent_id': 'target-parent'},
                 {'id': 'br', 'source_id': 'BR'}, {'id': 'outside', 'source_id': 'other'},
                 {'id': 'target-parent', 'source_id': producer.TARGET, 'parent_id': None}]
        relations = [{'id': 'kept', 'members': [{'item_id': 'target-child'}, {'item_id': 'br'}]},
                     {'id': 'outside-only', 'members': [{'item_id': 'outside'}, {'item_id': 'br'}]},
                     {'id': 'target-target', 'members': [{'item_id': 'target-child'}, {'item_id': 'target-parent'}]}]
        (root / 'data/bundles').mkdir(parents=True)
        parts = []
        for index, (kind, rows) in enumerate([('items', items[:2]), ('items', items[2:]), ('relations', relations)]):
            raw = b''.join(canonical(row)+b'\n' for row in rows)
            data = gzip.compress(raw, mtime=0)
            path = f'data/bundles/{index}.jsonl.gz'
            (root / path).write_bytes(data)
            parts.append({'kind': kind, 'path': path, 'sha256': hashlib.sha256(data).hexdigest(),
                          'bytes': len(data), 'decoded_sha256': hashlib.sha256(raw).hexdigest(),
                          'decoded_bytes': len(raw), 'records': len(rows)})
        return {'parts': parts}, items, relations

    def test_stream_retains_target_parents_full_relation_members_and_context_only(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            base, items, relations = self.fixture(root)
            selected, linked = producer._load_scoped_context(root, base, {producer.TARGET, 'BR'})
            self.assertEqual(selected, [items[0], items[1], items[3]])
            self.assertEqual(linked, [relations[0], relations[2]])
            self.assertEqual(selected[0]['parent_id'], selected[2]['id'])
            self.assertEqual(linked[0]['members'][1]['item_id'], 'br')

    def test_stream_rejects_changed_part_digest_or_decoded_census(self):
        import tempfile
        for field in ('sha256', 'decoded_sha256', 'records'):
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                root = Path(directory).resolve()
                base, _, _ = self.fixture(root)
                base['parts'][0][field] = 'invalid' if field != 'records' else 99
                with self.assertRaises(ValueError):
                    producer._load_scoped_context(root, base, {producer.TARGET, 'BR'})
