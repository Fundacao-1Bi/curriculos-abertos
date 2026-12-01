"""Pure fixtures for common-base sample, coverage and relation planning."""
import copy
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

MODULE = Path(__file__).resolve().parents[2] / 'scripts/prepare-common-base-plan.py'
spec = importlib.util.spec_from_file_location('common_base_planner', MODULE)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': 's', 'sha256': 'a' * 64, 'uf': 'RO'}
        self.item = {'id': 'i', 'source_id': 's', 'uf': 'RO', 'kind': 'objetivo', 'code': 'X', 'text': 'literal',
                     'positions': [{'stage': 'EI', 'component': 'Campo', 'years': [1]}],
                     'evidence': [{'source_id': 's', 'page': 2, 'excerpt': 'literal'}]}
        self.sample = {'item_id': 'i', 'source_id': 's', 'uf': 'RO', 'code': 'X', 'stage': 'EI', 'component': 'Campo',
                       'artifact_sha256': 'a' * 64, 'page': 2, 'literal_text_in_page': True,
                       'position': copy.deepcopy(self.item['positions']), 'evidence': copy.deepcopy(self.item['evidence']),
                       'text_sha256': hashlib.sha256(b'literal').hexdigest(), 'review': 'rich historical proof'}

    def test_rich_unchanged_sample_wins_and_alternative_is_archived(self):
        proposed = {k: v for k, v in self.sample.items() if k not in ('position', 'evidence', 'text_sha256', 'review')}
        proposed['literal_text_in_page'] = False
        values, decisions = m.merge_samples([self.sample], [proposed], [self.item], [copy.deepcopy(self.item)], self.source, self.source)
        self.assertEqual(values, [self.sample])
        self.assertEqual(decisions['preserved_count'], 1)
        self.assertEqual(decisions['alternatives'][0]['sample'], proposed)
        self.assertEqual(decisions['invalidated'], [])

    def test_documentary_change_invalidates_old_and_adds_bound_new(self):
        item = copy.deepcopy(self.item)
        item['text'] = 'new text'
        item['evidence'][0]['excerpt'] = 'new text'
        new_sample = copy.deepcopy(self.sample)
        new_sample['text_sha256'] = hashlib.sha256(b'new text').hexdigest()
        new_sample['evidence'] = copy.deepcopy(item['evidence'])
        values, decisions = m.merge_samples([self.sample], [new_sample], [self.item], [item], self.source, self.source)
        self.assertEqual(values, [new_sample])
        self.assertEqual(decisions['invalidated'][0]['reason'], 'documentary_payload_changed')
        self.assertEqual(decisions['invalidated'][0]['sample'], self.sample)

    def test_new_sample_must_bind_full_anchor(self):
        proposed = dict(self.sample, artifact_sha256='0' * 64)
        with self.assertRaisesRegex(ValueError, 'Staged sample is not bound'):
            m.merge_samples([], [proposed], [self.item], [self.item], self.source, self.source)

    def test_coverage_scope_is_transitive(self):
        rows = [{'source_ids': ['A', 'B']}, {'source_ids': ['B', 'C']}, {'source_ids': ['C', 'D']}, {'source_ids': ['Z']}]
        self.assertEqual(m.coverage_scope(rows, {'A'}), {'A', 'B', 'C', 'D'})

    def test_relation_with_other_valid_local_member_is_refused(self):
        relation = {'id': 'r', 'members': [{'item_id': 'false', 'role': 'source'}, {'item_id': 'br', 'role': 'target'}]}
        self.assertTrue(m.removable_relation(relation, {'false'}, {'false'}))
        relation['members'].append({'item_id': 'valid', 'role': 'source'})
        with self.assertRaisesRegex(ValueError, 'valid local members'):
            m.removable_relation(relation, {'false'}, {'false', 'valid'})
        relation['members'][-1]['role'] = 'target'
        with self.assertRaisesRegex(ValueError, 'valid local members'):
            m.removable_relation(relation, {'false'}, {'false', 'valid'})

    def grouped_fixture(self):
        source = {'id': 's', 'uf': 'RO'}
        items = {'false': dict(self.item, id='false', code='EF07CI06'),
                 'valid': dict(self.item, id='valid', code='EF07CI06', evidence=[{'source_id': 's', 'page': 200, 'excerpt': 'valid literal'}])}
        target = 'ca:br-bncc:EF07CI06'
        key = '|'.join(('s', 'literal-national-code', target, 'referencia_nacional'))
        relation = {'id': 'ca:relation:' + hashlib.sha256(key.encode()).hexdigest()[:24],
                    'method': 'documented-code-rules-v1.2.0', 'rule_id': 'literal-national-code',
                    'relation_type': 'referencia_nacional', 'origin': 'declaracao_fonte', 'technical_validation_status': 'literal_code_checked',
                    'members': [{'item_id': target, 'role': 'target', 'scope': 'national reference item'},
                                {'item_id': 'false', 'role': 'source', 'scope': 'literal'},
                                {'item_id': 'valid', 'role': 'source', 'scope': 'literal'}],
                    'evidence': copy.deepcopy(items['false']['evidence']),
                    'review_events': [{'actor_type': 'automated', 'actor_id': 'historical', 'result': 'original proof'}]}
        return source, items, relation

    def test_documented_group_keeps_id_valid_member_and_rebinds_evidence(self):
        source, items, relation = self.grouped_fixture()
        revised, ledger = m.grouped_relation_correction(relation, {'false'}, items, {'valid': items['valid']},
                                                        {'s': source}, {'s': source}, at='2026-11-05T00:00:00Z')
        self.assertEqual(revised['id'], relation['id'])
        self.assertEqual([v['item_id'] for v in revised['members']], ['ca:br-bncc:EF07CI06', 'valid'])
        self.assertEqual(revised['evidence'], items['valid']['evidence'])
        self.assertEqual(revised['review_events'][:-1], relation['review_events'])
        self.assertEqual(ledger['removed_member_ids'], ['false'])
        self.assertEqual(ledger['before_payload'], relation)
        self.assertEqual(relation['members'][1]['item_id'], 'false')

    def test_grouped_id_or_source_or_method_mismatch_is_refused(self):
        source, items, relation = self.grouped_fixture()
        for field, value in [('id', 'forged'), ('method', 'lexical')]:
            bad = dict(relation, **{field: value})
            with self.assertRaises(ValueError):
                m.grouped_relation_correction(bad, {'false'}, items, {'valid': items['valid']}, {'s': source}, {'s': source}, at='fixed')
        foreign = copy.deepcopy(items); foreign['valid']['source_id'] = 'other'
        with self.assertRaisesRegex(ValueError, 'same source'):
            m.grouped_relation_correction(relation, {'false'}, foreign, {'valid': foreign['valid']}, {'s': source}, {'s': source}, at='fixed')

    def test_documented_code_rule_group_uses_same_rule_evidence(self):
        source, items, relation = self.grouped_fixture()
        rule = {'id': 'code-rule', 'pattern': r'RO[.](EF07CI06)', 'national_code_group': 1,
                'relation_type': 'referencia_nacional', 'evidence': {'source_id': 's', 'page': 10, 'excerpt': 'code rule'}}
        source['code_rules'] = [rule]
        for item in items.values():
            item['code'] = 'RO.EF07CI06'
        relation.update(rule_id='code-rule', origin='regra_fonte', technical_validation_status='documented_source_rule_applied')
        key = '|'.join(('s', 'code-rule', 'ca:br-bncc:EF07CI06', 'referencia_nacional'))
        relation['id'] = 'ca:relation:' + hashlib.sha256(key.encode()).hexdigest()[:24]
        revised, _ = m.grouped_relation_correction(relation, {'false'}, items, {'valid': items['valid']},
                                                  {'s': source}, {'s': source}, at='fixed')
        self.assertEqual(revised['evidence'], [rule['evidence']])
        self.assertEqual(revised['id'], relation['id'])
        changed = copy.deepcopy(source); changed['code_rules'][0]['national_code_group'] = 2
        with self.assertRaisesRegex(ValueError, 'missing or changed'):
            m.grouped_relation_correction(relation, {'false'}, items, {'valid': items['valid']},
                                         {'s': source}, {'s': changed}, at='fixed')

    def test_coverage_pending_preserves_unaffected_source_and_historical_proof(self):
        row = {'uf': 'RO', 'source_ids': ['s', 'other'], 'ready': True, 'reconciled': True,
               'whole_source_reconciliation_complete': True, 'whole_sources_reconciled': ['s', 'other'],
               'whole_sources_pending': [], 'reconciled_parts': [{'source_id': 's', 'part': 'A'}, {'source_id': 'other', 'part': 'B'}],
               'reconciled_parts_count': 2, 'reconciliation_issues': [{'source_id': 'other', 'issue': 'existing'}],
               'processed_parts': [{'source_id': 's', 'part': 'A'}]}
        old = copy.deepcopy(row)
        m.invalidate_coverage(row, {'s'})
        self.assertFalse(row['whole_source_reconciliation_complete'])
        self.assertEqual(row['whole_sources_reconciled'], ['other'])
        self.assertEqual(row['whole_sources_pending'], ['s'])
        self.assertEqual(row['reconciled_parts'], [{'source_id': 'other', 'part': 'B'}])
        self.assertEqual(row['pending_reconciliation_parts'][0]['part'], 'A')
        self.assertEqual(row['historical_reconciliation_before_common_base']['fields']['reconciled_parts'], old['reconciled_parts'])
        self.assertEqual(row['processed_parts'], old['processed_parts'])
        self.assertIn(old['reconciliation_issues'][0], row['reconciliation_issues'])
        sp = {'uf': 'SP', 'source_ids': ['sp'], 'ready': True}
        self.assertEqual(m.invalidate_coverage(sp, {'s'}), sp)

    def test_catalogue_preserves_exact_decimal_and_rejects_bool_number_duplicate(self):
        with tempfile.TemporaryDirectory(prefix='common-planner-fixture-') as temp:
            root = Path(temp).resolve()
            directory = root / 'data/manifests'
            directory.mkdir(parents=True)
            (directory / 'a.json').write_bytes(b'[{"id":"s","value":9007199254740993.0001}]')
            sources = m.load_catalog(root)
            self.assertEqual(m.c.canonical(sources['s']['value']), b'9007199254740993.0001')
            (directory / 'b.json').write_bytes(b'[{"id":"s","value":true}]')
            with self.assertRaisesRegex(ValueError, 'Conflicting catalogue'):
                m.load_catalog(root)

    def test_es_baseline_uses_pinned_stage_path_and_independent_lineage(self):
        with tempfile.TemporaryDirectory(prefix='common-planner-fixture-') as temp:
            root = Path(temp).resolve()
            run = root / 'run'
            (run / 'source-baselines').mkdir(parents=True)
            es = run / 'staged-es'
            (es / 'source-baselines').mkdir(parents=True)
            correct = es / 'source-baselines/s.jsonl'
            correct.write_bytes(b'{"id":"i"}\n')
            (run / 'source-baselines/s.jsonl').write_bytes(b'stale')
            digest = hashlib.sha256(correct.read_bytes()).hexdigest()
            report = {'baseline_path': str(correct.relative_to(root)), 'baseline_sha256': digest}
            lineage = {'source_preimages': {'s': {'count': 1, 'jsonl_sha256': digest}}}
            with patch.object(m, 'ROOT', root):
                selected, rows = m.source_baseline(run, es, 's', report, lineage)
            self.assertEqual(selected, correct)
            self.assertEqual(rows, [{'id': 'i'}])


if __name__ == '__main__':
    unittest.main()
