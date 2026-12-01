"""Small file-only fixtures for the standalone common-base composer."""
import copy
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

MODULE = Path(__file__).resolve().parents[2] / 'scripts/compose-common-base.py'
spec = importlib.util.spec_from_file_location('common_base_composer', MODULE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


class CommonBaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='common-base-unit-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'data/bundles/base').mkdir(parents=True)
        (self.root / 'data/schema').mkdir(parents=True)
        self.source = lambda sid, uf: {'id': sid, 'uf': uf, 'stages': ['EI'], 'sha256': 'a' * 64}
        self.sources = [self.source('sp-source', 'SP'), self.source('to-source', 'TO'), self.source('br-source', 'BR')]
        def item(ident, sid, uf, text):
            return {'id': ident, 'source_id': sid, 'uf': uf, 'text': text,
                    'positions': [{'stage': 'EI', 'component': None}], 'evidence': [{'source_id': sid, 'page': 1}], 'parent_id': None, 'code': None}
        self.sp = item('sp-1', 'sp-source', 'SP', 'SP consolidated')
        self.to = item('to-1', 'to-source', 'TO', 'old TO')
        self.br = item('br-1', 'br-source', 'BR', 'BR reference')
        self.rel = {'id': 'r1', 'members': [{'item_id': 'to-1', 'role': 'source'}, {'item_id': 'br-1', 'role': 'target'}], 'evidence': []}
        schema = {'$schema': 'https://json-schema.org/draft/2020-12/schema', '$defs': {
            'Source': {'type': 'object', 'required': ['id', 'uf', 'stages']},
            'Learning': {'type': 'object', 'required': ['id', 'source_id', 'uf', 'text', 'positions', 'evidence', 'parent_id']},
            'Relation': {'type': 'object', 'required': ['id', 'members', 'evidence']}}}
        schema_raw = encoded(schema)
        (self.root / 'data/schema/fixture.json').write_bytes(schema_raw)
        self.parts = [self.part('items', 'i1', [self.sp, self.to]), self.part('items', 'i2', [self.br]), self.part('relations', 'r1', [self.rel])]
        identities = {}
        for kind in ('items', 'relations'):
            identities[kind + '_jsonl_sha256'] = digest(b''.join(gzip.decompress((self.root / p['path']).read_bytes()) for p in self.parts if p['kind'] == kind))
        self.base = {'format': 'curriculos-abertos/sharded-v1', 'id': 'eca-fixture', 'schema_version': '1.1.0',
                     'schema_path': 'data/schema/fixture.json', 'schema_sha256': digest(schema_raw),
                     'created_at': '2026-11-05T00:00:00Z', 'sources': self.sources, 'source_count': 3,
                     'item_count': 3, 'relation_count': 1, 'parts': self.parts,
                     'coverage': [{'source_ids': ['sp-source'], 'uf': 'SP', 'ready': True}, {'source_ids': ['to-source'], 'uf': 'TO', 'ready': False}],
                     'verification': {'samples': [{'source_id': 'sp-source', 'item_id': 'sp-1'}]},
                     'national_release_ready': False, 'content_identity': identities}
        raw = encoded(self.base)
        (self.root / 'data/bundles/base/snapshot.manifest.json').write_bytes(raw)
        self.replacement = [dict(self.to, text='reviewed TO'), dict(self.to, id='to-2', text='added TO')]
        replacement_raw = encoded(self.replacement)
        (self.root / 'replacement.json').write_bytes(replacement_raw)
        retention = b'{"owner":"fixture","purpose":"pure small unit test"}'
        (self.root / 'retention.json').write_bytes(retention)
        self.plan = {'version': 1, 'base': {'path': 'data/bundles/base/snapshot.manifest.json', 'sha256': digest(raw)},
                     'ancestors': [{'path': 'data/bundles/base/snapshot.manifest.json', 'sha256': digest(raw)}],
                     'output_directory': 'data/bundles/common-fixture', 'created_at': '2026-11-05T00:00:00Z',
                     'source_replacements': [{'source_id': 'to-source', 'path': 'replacement.json', 'sha256': digest(replacement_raw),
                                              'format': 'json', 'expected_before_count': 1,
                                              'expected_before_jsonl_sha256': digest(encoded(self.to) + b'\n')}],
                     'execution': {'retention_path': 'retention.json', 'retention_sha256': digest(retention),
                                   'minimum_free_gib': 15, 'max_output_bytes': 4 * 1024 * 1024}}

    def part(self, kind, name, rows):
        raw = b''.join(encoded(row) + b'\n' for row in rows)
        zipped = gzip.compress(raw, mtime=0)
        path = f'data/bundles/base/{name}.jsonl.gz'
        (self.root / path).write_bytes(zipped)
        return {'kind': kind, 'path': path, 'sha256': digest(zipped), 'bytes': len(zipped),
                'decoded_sha256': digest(raw), 'decoded_bytes': len(raw), 'records': len(rows)}

    def composer(self):
        (self.root / 'plan.json').write_bytes(encoded(self.plan))
        return module.Composer(self.root, 'plan.json')

    def change_replacement(self, records):
        raw = encoded(records)
        (self.root / 'replacement.json').write_bytes(raw)
        self.plan['source_replacements'][0]['sha256'] = digest(raw)

    def test_one_composition_reuses_shards_and_preserves_outside_bytes(self):
        composer = self.composer()
        result = composer.preflight()
        self.assertFalse((self.root / self.plan['output_directory']).exists())
        self.assertEqual(result['report']['shared_shards'], 2)
        self.assertEqual(result['report']['new_shards'], 1)
        self.assertEqual(result['manifest']['parent_publication'], self.base['id'])
        self.assertEqual(result['manifest']['verification'], self.base['verification'])
        self.assertEqual(result['manifest']['coverage'][0], self.base['coverage'][0])
        expected_outside = digest(encoded(self.sp) + b'\n' + encoded(self.br) + b'\n')
        self.assertEqual(result['report']['outside_target_jsonl_sha256']['items'], expected_outside)
        # Avoid relying on the host's actual free space in a file-only fixture.
        original = module.shutil.disk_usage
        module.shutil.disk_usage = lambda _: type('Disk', (), {'free': 100 * 1024 ** 3})()
        self.addCleanup(setattr, module.shutil, 'disk_usage', original)
        report = composer.execute()
        self.assertEqual(report['status'], 'composed_private')
        self.assertFalse((self.root / 'data/bundles/latest.json').exists())
        manifest_path = self.root / report['manifest_path']
        self.assertEqual(digest(manifest_path.read_bytes()), report['candidate_manifest_sha256'])
        manifest = json.loads(manifest_path.read_bytes())
        self.assertEqual(manifest['parts'][1:], self.parts[1:])
        decoded = gzip.decompress((self.root / manifest['parts'][0]['path']).read_bytes())
        self.assertTrue(decoded.startswith(encoded(self.sp) + b'\n'))
        self.assertEqual(manifest['item_count'], 4)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.composer()

    def test_bad_source_preimage_is_refused_before_writes(self):
        self.plan['source_replacements'][0]['expected_before_jsonl_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'source preimage'):
            self.composer().preflight()
        self.assertFalse((self.root / self.plan['output_directory']).exists())

    def test_outside_id_collision_is_refused(self):
        self.change_replacement([dict(self.to, id='sp-1')])
        with self.assertRaisesRegex(ValueError, 'collides outside'):
            self.composer().preflight()

    def test_parent_cycle_is_refused(self):
        self.change_replacement([dict(self.to, parent_id='to-2'), dict(self.to, id='to-2', parent_id='to-1')])
        with self.assertRaisesRegex(ValueError, 'cycle'):
            self.composer().preflight()

    def test_dangling_relation_is_refused(self):
        self.change_replacement([dict(self.to, id='to-2')])
        with self.assertRaisesRegex(ValueError, 'Dangling/invalid proposed relation'):
            self.composer().preflight()

    def test_corrupted_base_shard_is_refused(self):
        (self.root / self.parts[1]['path']).write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'Base shard checksum'):
            self.composer().preflight()

    def test_source_metadata_requires_complete_preimage(self):
        new_source = dict(self.sources[1], label='approved metadata')
        raw = encoded(new_source)
        (self.root / 'metadata.json').write_bytes(raw)
        self.plan['source_metadata'] = [{'source_id': 'to-source', 'preimage_sha256': '0' * 64,
                                         'value_path': 'metadata.json', 'value_sha256': digest(raw)}]
        with self.assertRaisesRegex(ValueError, 'metadata preimage'):
            self.composer()
        self.plan['source_metadata'][0]['preimage_sha256'] = digest(encoded(self.sources[1]))
        result = self.composer().preflight()
        self.assertEqual(result['manifest']['sources'][1], new_source)

    def test_input_changes_after_preflight_prevent_first_write(self):
        composer = self.composer()
        composer.preflight()
        (self.root / 'replacement.json').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'Input changed'):
            composer.execute()
        self.assertFalse((self.root / self.plan['output_directory']).exists())

    def test_metadata_scope_cannot_drop_coowning_source(self):
        self.base['coverage'][1]['source_ids'].append('sp-source')
        raw = encoded(self.base)
        (self.root / self.plan['base']['path']).write_bytes(raw)
        self.plan['base']['sha256'] = digest(raw)
        self.plan['ancestors'][0]['sha256'] = digest(raw)
        (self.root / 'coverage.json').write_bytes(b'[]')
        self.plan['coverage_replacements'] = [{'source_ids': ['to-source'], 'path': 'coverage.json',
                                              'sha256': digest(b'[]'), 'preimage_sha256': digest(encoded([self.base['coverage'][1]]))}]
        with self.assertRaisesRegex(ValueError, 'co-owning'):
            self.composer()

    def rewrite_base(self):
        raw = encoded(self.base)
        (self.root / self.plan['base']['path']).write_bytes(raw)
        self.plan['base']['sha256'] = digest(raw)
        self.plan['ancestors'][0]['sha256'] = digest(raw)

    def test_changed_samples_require_explicit_replacement(self):
        self.base['verification']['samples'].append({'source_id': 'to-source', 'item_id': 'to-1', 'text': 'old TO'})
        self.rewrite_base()
        with self.assertRaisesRegex(ValueError, 'Changed sampled item'):
            self.composer().preflight()
        proposed = [{'source_id': 'to-source', 'item_id': 'to-1', 'text': 'reviewed TO', 'literal_text_in_page': False,
                     'uf': 'TO', 'stage': 'EI', 'component': None, 'page': 1, 'code': None, 'artifact_sha256': 'a' * 64}]
        raw = encoded(proposed)
        (self.root / 'samples.json').write_bytes(raw)
        self.plan['sample_replacements'] = [{'source_id': 'to-source', 'path': 'samples.json', 'sha256': digest(raw),
                                            'preimage_sha256': digest(encoded([self.base['verification']['samples'][1]])),
                                            'invalidations': [{'preimage_sha256': digest(encoded(self.base['verification']['samples'][1])), 'reason': 'Text changed in replacement item'}]}]
        result = self.composer().preflight()
        self.assertEqual(result['manifest']['verification']['samples'][0], self.base['verification']['samples'][0])
        self.assertEqual(result['manifest']['verification']['samples'][1], proposed[0])

    def test_sample_only_update_binds_to_unchanged_base_item(self):
        self.plan['source_replacements'] = []
        sample = {'source_id': 'sp-source', 'item_id': 'sp-1', 'uf': 'SP', 'stage': 'EI',
                  'component': None, 'page': 1, 'code': None, 'literal_text_in_page': True,
                  'artifact_sha256': 'a' * 64, 'text_sha256': digest(self.sp['text'].encode())}
        def set_sample(value):
            raw = encoded([value])
            (self.root / 'samples.json').write_bytes(raw)
            self.plan['sample_replacements'] = [{'source_id': 'sp-source', 'path': 'samples.json',
                'sha256': digest(raw), 'preimage_sha256': digest(encoded(self.base['verification']['samples'])),
                'invalidations': [{'preimage_sha256': digest(encoded(self.base['verification']['samples'][0])), 'reason': 'Replace incomplete legacy fixture with bound sample'}]}]
        set_sample(sample)
        self.assertEqual(self.composer().preflight()['manifest']['verification']['samples'], [sample])
        for changed in ({'item_id': 'missing'}, {'page': 9}, {'text_sha256': 'b' * 64}, {'component': 'wrong'}):
            set_sample(dict(sample, **changed))
            with self.assertRaises(ValueError):
                self.composer().preflight()

    def test_sample_removal_requires_individual_decision_with_exact_preimage(self):
        self.plan['source_replacements'] = []
        old = self.base['verification']['samples'][0]
        second = {'source_id': 'sp-source', 'item_id': 'sp-2'}
        self.base['verification']['samples'].append(second)
        self.rewrite_base()
        def prepare(samples, decisions):
            raw = encoded(samples)
            (self.root / 'samples.json').write_bytes(raw)
            self.plan['sample_replacements'] = [{'source_id': 'sp-source', 'path': 'samples.json', 'sha256': digest(raw),
                'preimage_sha256': digest(encoded([old, second])), 'invalidations': decisions}]
        for samples, decisions in (([], []), ([old], []), ([], [{'preimage_sha256': digest(encoded(old)), 'reason': 'reviewed'}]),
                                   ([old], [{'preimage_sha256': digest(encoded(second)), 'reason': '  '}]),
                                   ([old], [{'preimage_sha256': '0' * 64, 'reason': 'reviewed'}])):
            prepare(samples, decisions)
            with self.assertRaises(ValueError):
                self.composer()
        # Explicit decisions are recorded in the pinned plan; no item validation
        # is needed when this fixture deliberately removes every sample.
        prepare([], [{'preimage_sha256': digest(encoded(x)), 'reason': 'fixture reviewed'} for x in (old, second)])
        self.assertEqual(self.composer().preflight()['manifest']['verification']['samples'], [])

    def test_output_budget_refuses_before_directory_creation(self):
        self.plan['execution']['max_output_bytes'] = 1
        composer = self.composer()
        composer.preflight()
        with self.assertRaisesRegex(ValueError, 'output budget'):
            composer.execute()
        self.assertFalse((self.root / self.plan['output_directory']).exists())

    def test_relation_replacement_must_preserve_other_local_source_members(self):
        self.rel['members'].append({'item_id': 'sp-1', 'role': 'source'})
        updated = self.part('relations', 'r1', [self.rel])
        self.base['parts'][2] = updated
        self.base['content_identity']['relations_jsonl_sha256'] = digest(encoded(self.rel) + b'\n')
        self.rewrite_base()
        replacement = dict(self.rel, members=[m for m in self.rel['members'] if m['item_id'] != 'sp-1'])
        raw = encoded([replacement])
        (self.root / 'relations.json').write_bytes(raw)
        self.plan['relation_replacements'] = [{'source_ids': ['to-source'], 'path': 'relations.json', 'sha256': digest(raw), 'format': 'json',
                                              'expected_before_count': 1, 'expected_before_jsonl_sha256': digest(encoded(self.rel) + b'\n')}]
        with self.assertRaisesRegex(ValueError, 'Cross-source relation member'):
            self.composer().preflight()

    def test_noop_plan_reuses_every_shard_and_new_identity(self):
        self.plan['source_replacements'] = []
        result = self.composer().preflight()
        self.assertEqual(result['report']['new_shards'], 0)
        self.assertEqual(result['manifest']['parts'], self.parts)
        self.assertEqual(result['manifest']['content_identity']['items_jsonl_sha256'], self.base['content_identity']['items_jsonl_sha256'])
        self.assertNotEqual(result['manifest']['id'], self.base['id'])
        self.assertEqual(result['report']['outside_target_before_jsonl_sha256'], result['report']['outside_target_jsonl_sha256'])

    def test_new_producer_does_not_claim_historical_parser(self):
        historical = {'producer_fingerprint': {'algorithm': 'old-parser', 'sha256': 'a' * 64},
                      'build_context': {'parser_fingerprint': 'historical-parser', 'runtime': {'python': 'old'}},
                      'changelog': [{'type': 'historical-extraction'}], 'coverage_statement': 'historical coverage'}
        self.base.update(historical)
        self.rewrite_base()
        manifest = self.composer().preflight()['manifest']
        self.assertEqual(manifest['common_base_consolidation']['inherited_build_metadata'], historical)
        self.assertEqual(manifest['producer_fingerprint']['algorithm'], 'sha256-of-composer-file-bytes')
        self.assertEqual(manifest['producer_fingerprint']['sha256'], digest(MODULE.read_bytes()))
        self.assertNotIn('parser_fingerprint', manifest['build_context'])
        self.assertFalse(manifest['build_context']['new_extraction_performed'])
        self.assertEqual(manifest['changelog'][0]['type'], 'common_base_composition')
        self.assertNotIn(historical['changelog'][0], manifest['changelog'])
        self.assertIn('SP curriculum records are inherited unchanged', manifest['coverage_statement'])
        self.assertFalse(manifest['national_release_ready'])

    def test_rich_sample_preserves_exact_subset_of_multiple_positions(self):
        item = copy.deepcopy(self.to)
        item['positions'] = [{'stage': 'EI', 'component': 'Campo', 'years': [1]}, {'stage': 'EF', 'component': 'Outra', 'years': [2]}]
        self.sources[1]['stages'] = ['EI', 'EF']
        self.to = item
        self.parts[0] = self.part('items', 'i1', [self.sp, self.to])
        self.base['content_identity']['items_jsonl_sha256'] = digest(encoded(self.sp) + b'\n' + encoded(self.to) + b'\n' + encoded(self.br) + b'\n')
        sample = {'source_id': 'to-source', 'item_id': 'to-1', 'uf': 'TO', 'stage': 'EI', 'component': 'Campo',
                  'page': 1, 'code': None, 'literal_text_in_page': True, 'artifact_sha256': 'a' * 64,
                  'position': [copy.deepcopy(item['positions'][0])], 'evidence': copy.deepcopy(item['evidence']),
                  'text_sha256': digest(item['text'].encode()), 'year_stratum': 1, 'review': 'historical rich sample'}
        self.base['verification']['samples'].append(sample)
        self.rewrite_base()
        self.change_replacement([copy.deepcopy(item)])
        self.plan['source_replacements'][0]['expected_before_jsonl_sha256'] = digest(encoded(item) + b'\n')
        result = self.composer().preflight()
        self.assertEqual(result['manifest']['verification']['samples'][-1], sample)
        # A same-item position from a different stage cannot certify this stratum.
        sample['position'] = [copy.deepcopy(item['positions'][1])]
        self.rewrite_base()
        # Explicit replacement skips the stale-item check but must still fail
        # the independent stratum anchor validation.
        raw = encoded([sample])
        (self.root / 'samples.json').write_bytes(raw)
        self.plan['sample_replacements'] = [{'source_id': 'to-source', 'path': 'samples.json', 'sha256': digest(raw),
                                            'preimage_sha256': digest(encoded([sample]))}]
        with self.assertRaisesRegex(ValueError, 'stratum position'):
            self.composer().preflight()
        sample['position'] = [dict(item['positions'][0], years=[99])]
        raw = encoded([sample])
        (self.root / 'samples.json').write_bytes(raw)
        self.plan['sample_replacements'][0]['sha256'] = digest(raw)
        self.rewrite_base()
        self.plan['sample_replacements'][0]['preimage_sha256'] = digest(encoded([sample]))
        with self.assertRaisesRegex(ValueError, 'stratum position'):
            self.composer().preflight()

    def test_exact_numbers_and_boolean_distinction(self):
        value = module.parse(b'{"n":9007199254740993.0001,"b":true}')
        self.assertEqual(module.canonical(value), b'{"b":true,"n":9007199254740993.0001}')
        self.assertFalse(module.same(module.parse(b'true'), module.parse(b'1')))
        self.assertTrue(module.same(module.parse(b'1'), module.parse(b'1.0')))
        with self.assertRaisesRegex(ValueError, 'Duplicate JSON key'):
            module.parse(b'{"x":1,"x":2}')


if __name__ == '__main__':
    unittest.main()
