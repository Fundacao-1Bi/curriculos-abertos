"""Source-bound SE EM LP scope routing; fixtures never rewrite candidate data."""
import copy
import gzip
import json
import unittest
from pathlib import Path

from progressive_census import census_attests_sample_position
from progressive_delivery import inspect_progressive
from se_em_language_scope_alias import (
    AREA,
    EXPECTED_LGG, EXPECTED_LP, EXPECTED_TOTAL, LOCAL_COMPONENT, PDF_SHA,
    PORTABILITY_AUDIT_PATH, PORTABILITY_PATH, SOURCE, SOURCE_UF,
    SUCCESSOR_MANIFEST_SHA, CA0577_MANIFEST_PATH, CA0577_MANIFEST_SHA,
    CA0577_PLAN_PATH, CA0577_REPORT_PATH, CA0577_PRESERVATION_PATH,
    _validate_ca0577_delta, _validate_ca0577_se_items, _validate_successor_rows,
    _verify_ca0577_go_item_delta,
    compile_alias_reviewer,
    compile_ca0577_alias_reviewer, compile_manifest_alias_reviewer,
    compile_successor_alias_reviewer,
)


ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = ROOT / 'data/bundles/em-long-run-se-successor-20261116-r2/snapshot.manifest.json'
CENSUS_PATH = ROOT / 'var/jobs/em-national-20261116-r1/reviews/se-lgg-source-census-p22-89-luna-v1.json'
SCOPE_PATH = ROOT / 'var/jobs/em-national-20261116-r1/reviews/se-lgg-lp-scope-peer-luna-v1.json'
SUCCESSOR_MANIFEST_PATH = ROOT / 'data/bundles/em-rs-chsa-source-successor-20261118-exec-r1/snapshot.manifest.json'


class SeEmLanguageScopeAlias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest_bytes = MANIFEST_PATH.read_bytes()
        cls.census_bytes = CENSUS_PATH.read_bytes()
        cls.scope_bytes = SCOPE_PATH.read_bytes()
        cls.manifest = json.loads(cls.manifest_bytes)
        cls.census = json.loads(cls.census_bytes)
        cls.reviewer = staticmethod(compile_alias_reviewer(
            cls.manifest_bytes, cls.census_bytes, cls.scope_bytes))
        expected_ids = {row['current_candidate']['item_id'] for row in cls.census['occurrences']}
        shard_path = ROOT / cls.census['input_hashes']['candidate_shard']['path']
        cls.items = {}
        with gzip.open(shard_path, 'rt', encoding='utf-8') as stream:
            for line in stream:
                item = json.loads(line)
                if item.get('id') in expected_ids:
                    cls.items[item['id']] = item
        cls.source = next(source for source in cls.manifest['sources'] if source.get('id') == SOURCE)
        cls.samples = [sample for sample in cls.manifest['verification']['samples']
                       if sample.get('source_id') == SOURCE]

    def setUp(self):
        self.source = copy.deepcopy(type(self).source)

    def _language_census(self, rows=None):
        rows = rows or type(self).census['occurrences']
        units = []
        for occurrence in rows:
            source_row = occurrence['source']
            candidate = occurrence['current_candidate']
            page = source_row['physical_pdf_page']
            units.append({
                'label': f"{candidate['code']} p{page}",
                'page_start': page,
                'page_end': page,
                'evidence_page': page,
                'excerpt': candidate['code'],
                'stratum': 'FGB-coded-learning-occurrence',
                'expected_learning_count': 1,
                'item_ids': [candidate['item_id']],
            })
        return {
            'stage': 'EM',
            'component': AREA,
            'artifact_sha256': PDF_SHA,
            'method': 'synthetic unit-test fixture only',
            'reviewer': 'unit test',
            'independent_of_extraction': True,
            'units': units,
        }

    def _inspection(self, alias, items=None, samples=None, source=None):
        source = copy.deepcopy(source or self.source)
        bundle = {
            'sources': [source],
            'items': list(items if items is not None else type(self).items.values()),
            'verification': {'samples': list(samples or [])},
            'coverage': [],
        }
        return inspect_progressive(
            bundle, [source], required_ufs=(SOURCE_UF,), required_stages=('EM',),
            literal_reviewer=lambda *_: True,
            census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: False,
            scoped_alias_reviewer=type(self).reviewer if alias else None,
        )

    def test_all_54_lp_records_resolve_exactly_and_without_mutation(self):
        lp = [row for row in self.census['occurrences']
              if row['current_candidate']['code'].startswith('EM13LP')]
        self.assertEqual(len(lp), EXPECTED_LP)
        before = copy.deepcopy((self.source, type(self).items))
        for occurrence in lp:
            item = type(self).items[occurrence['current_candidate']['item_id']]
            self.assertEqual(type(self).reviewer(item, self.source), ('EM', AREA))
        self.assertEqual((self.source, type(self).items), before)

    def test_wrong_identity_position_or_preimage_fails_closed(self):
        occurrence = next(row for row in self.census['occurrences']
                          if row['current_candidate']['code'] == 'EM13LP40')
        original = type(self).items[occurrence['current_candidate']['item_id']]
        self.assertIsNotNone(type(self).reviewer(original, self.source))
        mutations = (
            ('id', lambda item, source: item.__setitem__('id', item['id'] + '-other')),
            ('code', lambda item, source: item.__setitem__('code', 'EM13LP41')),
            ('text', lambda item, source: item.__setitem__('text', item['text'] + ' alterado')),
            ('source', lambda item, source: item.__setitem__('source_id', 'outra-fonte')),
            ('uf', lambda item, source: item.__setitem__('uf', 'RO')),
            ('stage', lambda item, source: item['positions'][0].__setitem__('stage', 'EF')),
            ('component', lambda item, source: item['positions'][0].__setitem__('component', AREA)),
            ('area', lambda item, source: item['positions'][0].__setitem__('area', 'Matemática')),
            ('extra_position', lambda item, source: item['positions'].append(copy.deepcopy(item['positions'][0]))),
            ('page', lambda item, source: item['evidence'][0].__setitem__('page', 80)),
            ('locator', lambda item, source: item['evidence'][0].__setitem__('locator', 'table:other')),
            ('pdf', lambda item, source: source.__setitem__('sha256', '0' * 64)),
            ('source_uf', lambda item, source: source.__setitem__('uf', 'RO')),
        )
        for name, mutate in mutations:
            with self.subTest(name=name):
                item, source = copy.deepcopy(original), copy.deepcopy(self.source)
                mutate(item, source)
                self.assertIsNone(type(self).reviewer(item, source))

    def test_scope_routing_keeps_four_declared_areas_and_adds_all_lp_to_linguagens(self):
        before = self._inspection(alias=False)
        after = self._inspection(alias=True)
        expected_areas = set(self.source['stage_component_inventory']['EM'])
        self.assertEqual({row['component'] for row in after['scope_readiness']}, expected_areas)
        self.assertNotIn(LOCAL_COMPONENT, {row['component'] for row in after['scope_readiness']})
        language_before = next(row for row in before['scope_readiness'] if row['component'] == AREA)
        language_after = next(row for row in after['scope_readiness'] if row['component'] == AREA)
        self.assertEqual(language_before['item_count'], EXPECTED_LGG)
        self.assertEqual(language_after['item_count'], EXPECTED_TOTAL)
        self.assertEqual(len(after['scope_readiness']), 4)

    def test_ambiguous_inventory_does_not_apply_the_alias(self):
        self.source['stage_component_inventory']['EM'].append(AREA + ' ')
        result = self._inspection(alias=True, source=self.source)
        language = next(row for row in result['scope_readiness'] if row['component'] == AREA)
        self.assertEqual(language['item_count'], EXPECTED_LGG)
        self.assertIn('ambiguous_component_inventory', language['issues'])

    def test_area_census_attests_lp_sample_only_after_original_anchor(self):
        sample = next(sample for sample in self.samples if sample.get('code') == 'EM13LP40')
        item = type(self).items[sample['item_id']]
        self.source['progressive_census'] = [self._language_census()]
        self.assertEqual(sample['component'], LOCAL_COMPONENT)
        self.assertFalse(census_attests_sample_position(self.source, item, sample))
        self.assertFalse(census_attests_sample_position(self.source, item, sample, ('EM', AREA)))
        alias = {'scoped_alias_reviewer': type(self).reviewer}
        self.assertTrue(census_attests_sample_position(self.source, item, sample, ('EM', AREA), **alias))

        wrong_label = copy.deepcopy(sample)
        wrong_label['component'] = AREA
        self.assertFalse(census_attests_sample_position(self.source, item, wrong_label, ('EM', AREA), **alias))
        wrong_page = copy.deepcopy(sample)
        wrong_page['page'] += 1
        self.assertFalse(census_attests_sample_position(self.source, item, wrong_page, ('EM', AREA), **alias))
        wrong_hash = copy.deepcopy(sample)
        wrong_hash['artifact_sha256'] = '0' * 64
        self.assertFalse(census_attests_sample_position(self.source, item, wrong_hash, ('EM', AREA), **alias))
        wrong_code = copy.deepcopy(sample)
        wrong_code['code'] = 'EM13LP41'
        self.assertFalse(census_attests_sample_position(self.source, item, wrong_code, ('EM', AREA), **alias))
        wrong_uf = copy.deepcopy(sample)
        wrong_uf['uf'] = 'RO'
        self.assertFalse(census_attests_sample_position(self.source, item, wrong_uf, ('EM', AREA), **alias))
        missing_census = copy.deepcopy(self.source)
        missing_census['progressive_census'] = []
        self.assertFalse(census_attests_sample_position(missing_census, item, sample, ('EM', AREA), **alias))
        stale_census = copy.deepcopy(self.source)
        stale_census['progressive_census'][0]['artifact_sha256'] = '0' * 64
        self.assertFalse(census_attests_sample_position(stale_census, item, sample, ('EM', AREA), **alias))
        self.source['progressive_census'].append(copy.deepcopy(self.source['progressive_census'][0]))
        self.assertFalse(census_attests_sample_position(self.source, item, sample, ('EM', AREA), **alias))

    def test_nonliteral_lp_sample_still_requires_typographic_evidence(self):
        self.source['progressive_census'] = [self._language_census()]
        for code in ('EM13LP40', 'EM13LP22'):
            with self.subTest(code=code):
                sample = next(sample for sample in self.samples if sample.get('code') == code)
                item = type(self).items[sample['item_id']]
                self.assertIs(sample['literal_text_in_page'], False)
                result = self._inspection(alias=True, items=type(self).items.values(),
                                           samples=[sample], source=self.source)
                self.assertTrue(any(error.get('item_id') == item['id']
                                    and error.get('issue') == 'sample_literal_failure'
                                    for error in result['errors']))
                self.assertFalse(any(row.get('item_id') == item['id']
                                     for row in result['sample_revalidations']))

                wrong_label = copy.deepcopy(sample)
                wrong_label['component'] = AREA
                bad_anchor = self._inspection(alias=True, items=type(self).items.values(),
                                              samples=[wrong_label], source=self.source)
                self.assertTrue(any(error.get('item_id') == item['id']
                                    and error.get('issue') == 'sample_anchor_mismatch'
                                    for error in bad_anchor['errors']))

    def test_only_same_content_successor_with_complete_census_can_recompile(self):
        manifest = copy.deepcopy(self.manifest)
        source = next(source for source in manifest['sources'] if source.get('id') == SOURCE)
        source['progressive_census'].append(self._language_census())
        successor_bytes = json.dumps(manifest, ensure_ascii=False, sort_keys=True,
                                      separators=(',', ':')).encode('utf-8')
        reviewer = compile_alias_reviewer(successor_bytes, self.census_bytes, self.scope_bytes)
        lp = next(row for row in self.census['occurrences']
                  if row['current_candidate']['code'].startswith('EM13LP'))
        item = type(self).items[lp['current_candidate']['item_id']]
        self.assertEqual(reviewer(item, self.source), ('EM', AREA))

        incomplete = copy.deepcopy(manifest)
        incomplete_source = next(source for source in incomplete['sources'] if source.get('id') == SOURCE)
        incomplete_census = incomplete_source['progressive_census'][-1]
        incomplete_census['units'].pop()
        incomplete_bytes = json.dumps(incomplete, ensure_ascii=False, sort_keys=True,
                                      separators=(',', ':')).encode('utf-8')
        with self.assertRaises(ValueError):
            compile_alias_reviewer(incomplete_bytes, self.census_bytes, self.scope_bytes)

    def test_stale_or_unreviewed_proof_bytes_cannot_compile(self):
        for manifest, census, scope in (
                (self.manifest_bytes + b' ', self.census_bytes, self.scope_bytes),
                (self.manifest_bytes, self.census_bytes + b' ', self.scope_bytes),
                (self.manifest_bytes, self.census_bytes, self.scope_bytes + b' ')):
            with self.subTest(manifest=manifest != self.manifest_bytes,
                              census=census != self.census_bytes,
                              scope=scope != self.scope_bytes):
                with self.assertRaises(ValueError):
                    compile_alias_reviewer(manifest, census, scope)

    def test_ca_a0ac_alias_is_successor_and_preimage_bound(self):
        manifest = SUCCESSOR_MANIFEST_PATH.read_bytes()
        portability = (ROOT / PORTABILITY_PATH).read_bytes()
        audit = (ROOT / PORTABILITY_AUDIT_PATH).read_bytes()
        reviewer = compile_successor_alias_reviewer(
            manifest, self.census_bytes, self.scope_bytes, portability, audit)
        successor = json.loads(manifest)
        source = next(row for row in successor['sources'] if row.get('id') == SOURCE)
        shard_path = ROOT / next(part['path'] for part in successor['parts']
                                 if part.get('path', '').endswith('items-rewrite-c8390d3fcd5d0b2f.jsonl.gz'))
        expected_rows = json.loads(portability)['rows']
        expected_ids = {row['item_id'] for row in expected_rows}
        items = {}
        with gzip.open(shard_path, 'rt', encoding='utf-8') as stream:
            for line in stream:
                item = json.loads(line)
                if item.get('id') in expected_ids:
                    items[item['id']] = item
        self.assertEqual(len(items), EXPECTED_TOTAL)
        families = {row['item_id']: row['family'] for row in expected_rows}
        self.assertEqual(sum(family == 'EM13LP' for family in families.values()), EXPECTED_LP)
        for item_id, item in items.items():
            if families[item_id] == 'EM13LP':
                self.assertEqual(reviewer(item, source), ('EM', AREA))
            else:
                self.assertIsNone(reviewer(item, source))
        # Scope routing is not a census receipt: ca-a0ac currently has no
        # Linguagens census, so the base sample remains unattested.
        self.assertFalse(any(row.get('stage') == 'EM' and row.get('component') == AREA
                             for row in source.get('progressive_census', [])))
        sample = next(row for row in self.samples if row.get('code') == 'EM13LP40')
        self.assertFalse(census_attests_sample_position(
            source, items[sample['item_id']], sample, ('EM', AREA),
            scoped_alias_reviewer=reviewer))
        for bad in (
                (manifest + b' ', self.census_bytes, self.scope_bytes, portability, audit),
                (manifest, self.census_bytes + b' ', self.scope_bytes, portability, audit),
                (manifest, self.census_bytes, self.scope_bytes, portability + b' ', audit),
                (manifest, self.census_bytes, self.scope_bytes, portability, audit + b' ')):
            with self.subTest(digests=[len(value) for value in bad]):
                with self.assertRaises(ValueError):
                    compile_successor_alias_reviewer(*bad)

    def test_manifest_router_preserves_base_and_rejects_unknown_identity(self):
        base = compile_manifest_alias_reviewer(ROOT, self.manifest_bytes)
        self.assertTrue(callable(base))
        successor_bytes = SUCCESSOR_MANIFEST_PATH.read_bytes()
        successor = compile_manifest_alias_reviewer(ROOT, successor_bytes)
        self.assertTrue(callable(successor))
        self.assertEqual(__import__('hashlib').sha256(successor_bytes).hexdigest(), SUCCESSOR_MANIFEST_SHA)
        self.assertIsNone(compile_manifest_alias_reviewer(ROOT, successor_bytes + b' '))

    def test_ca0577_alias_requires_exact_child_and_rebinds_all_107_preimages(self):
        manifest_bytes = (ROOT / CA0577_MANIFEST_PATH).read_bytes()
        self.assertEqual(__import__('hashlib').sha256(manifest_bytes).hexdigest(), CA0577_MANIFEST_SHA)
        reviewer = compile_manifest_alias_reviewer(ROOT, manifest_bytes)
        self.assertTrue(callable(reviewer))
        lp = next(row for row in self.census['occurrences']
                  if row['current_candidate']['code'].startswith('EM13LP'))
        lgg = next(row for row in self.census['occurrences']
                   if row['current_candidate']['code'].startswith('EM13LGG'))
        lp_item = type(self).items[lp['current_candidate']['item_id']]
        lgg_item = type(self).items[lgg['current_candidate']['item_id']]
        self.assertEqual(reviewer(lp_item, self.source), ('EM', AREA))
        self.assertIsNone(reviewer(lgg_item, self.source))
        with self.assertRaises(ValueError):
            compile_ca0577_alias_reviewer(ROOT, manifest_bytes + b' ')

    def test_ca0577_delta_guard_rejects_wrong_parent_and_unreviewed_go_delta(self):
        manifest = json.loads((ROOT / CA0577_MANIFEST_PATH).read_bytes())
        plan = json.loads((ROOT / CA0577_PLAN_PATH).read_bytes())
        composition = json.loads((ROOT / CA0577_REPORT_PATH).read_bytes())
        preservation = json.loads((ROOT / CA0577_PRESERVATION_PATH).read_bytes())
        self.assertIsNone(_validate_ca0577_delta(
            copy.deepcopy(manifest), copy.deepcopy(plan),
            copy.deepcopy(composition), copy.deepcopy(preservation)))

        wrong_parent = copy.deepcopy(manifest)
        wrong_parent['parent_publication'] = 'ca-unreviewed'
        with self.assertRaisesRegex(ValueError, 'identity or parent'):
            _validate_ca0577_delta(wrong_parent, plan, composition, preservation)

        wrong_delta = copy.deepcopy(plan)
        wrong_delta['provenance']['target']['after_item_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'GO delta'):
            _validate_ca0577_delta(manifest, wrong_delta, composition, preservation)

        lost_preservation = copy.deepcopy(composition)
        lost_preservation['outside_target_bytes_equal'] = False
        with self.assertRaisesRegex(ValueError, 'GO delta'):
            _validate_ca0577_delta(manifest, plan, lost_preservation, preservation)

    def test_ca0577_se_preimage_guard_rejects_missing_duplicate_and_edited_records(self):
        manifest = json.loads(SUCCESSOR_MANIFEST_PATH.read_bytes())
        portability = json.loads((ROOT / PORTABILITY_PATH).read_bytes())
        audit = json.loads((ROOT / PORTABILITY_AUDIT_PATH).read_bytes())
        mappings = _validate_successor_rows(
            manifest, type(self).census, json.loads(self.scope_bytes), portability, audit)
        rows = list(type(self).items.values())
        self.assertEqual(len(_validate_ca0577_se_items(rows, mappings)), EXPECTED_TOTAL)

        with self.assertRaisesRegex(ValueError, 'exact 107 reviewed IDs'):
            _validate_ca0577_se_items(rows[:-1], mappings)
        with self.assertRaisesRegex(ValueError, 'duplicate SE record ID'):
            _validate_ca0577_se_items(rows + [copy.deepcopy(rows[0])], mappings)

        edited = copy.deepcopy(rows)
        edited_item = next(item for item in edited if item['id'] in mappings)
        edited_item['text'] += ' editado'
        with self.assertRaisesRegex(ValueError, 'preimage/evidence mismatch'):
            _validate_ca0577_se_items(edited, mappings)

        wrong_locator = copy.deepcopy(rows)
        item = next(item for item in wrong_locator if item['id'] in mappings)
        item['evidence'][0]['locator'] = 'table:wrong'
        with self.assertRaisesRegex(ValueError, 'preimage/evidence mismatch'):
            _validate_ca0577_se_items(wrong_locator, mappings)

    def test_ca0577_go_delta_guard_accepts_exactly_one_area_change(self):
        base_rows = []
        with gzip.open(ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/items-00026.jsonl.gz', 'rt', encoding='utf-8') as stream:
            for line in stream:
                row = json.loads(line)
                if row.get('source_id') == 'go-dcgoem-portal-atual':
                    base_rows.append(row)
        replacement = [json.loads(line) for line in
                       (ROOT / 'var/jobs/em-go-p494-compose-real-20261118-r2/staging/source-replacement.jsonl').read_text().splitlines()]
        self.assertTrue(_verify_ca0577_go_item_delta(base_rows, replacement))

        changed_elsewhere = copy.deepcopy(replacement)
        changed_elsewhere[0]['editorial_note'] = 'unreviewed'
        with self.assertRaisesRegex(ValueError, 'outside the one pinned target'):
            _verify_ca0577_go_item_delta(base_rows, changed_elsewhere)

        edited_target = copy.deepcopy(replacement)
        target = next(row for row in edited_target if row['id'] == 'ca:go-dcgoem-portal-atual:3d255b2b0f06af2ff6bb')
        target['text'] += ' texto alterado'
        with self.assertRaisesRegex(ValueError, 'target changed beyond'):
            _verify_ca0577_go_item_delta(base_rows, edited_target)


if __name__ == '__main__':
    unittest.main()
