"""Published coverage must match the current source-derived scope inventory."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release_check import coverage_inventory_matches, inspect_coverage


def source(source_id='sp-source', stage='EI', components=None, organization_type='integrated'):
    components = ['Campo A'] if components is None else components
    return {
        'id': source_id,
        'uf': 'SP',
        'stages': [stage],
        'components': components,
        'stage_component_inventory': {stage: components},
        'normative_parts': ['Parte A'],
        'mandatory': True,
        'organization_type': organization_type,
        'inventory_evidence': {'path': 'isolated fixture', 'sha256': 'a' * 64},
    }


def coverage(uf='SP', stage='EI', component='Campo A', source_ids=None):
    return {
        'uf': uf, 'stage': stage, 'component': component,
        'source_ids': ['sp-source'] if source_ids is None else source_ids,
        'expected_parts': [], 'processed_parts': [], 'reconciled_parts': [],
        'critical_errors': [], 'pending': [], 'reconciliation_issues': [],
        'ready': True, 'reconciled': True,
    }


def bundle(rows, source_ids=None, documentary=False):
    items = [{'source_id': 'sp-source', 'kind': 'habilidade', 'positions': [{'stage': 'EI', 'component': 'Campo A'}]}]
    if documentary:
        items = [{'source_id': 'sp-source', 'kind': 'secao_normativa', 'positions': [{'stage': 'EM'}]}]
    return {'coverage': rows, 'items': items}


class CoverageInventory(unittest.TestCase):
    def setUp(self):
        self.inventory = [source()]
        self.scopes = {('SP', 'EI', 'Campo A')}
        self.mapping_evidence = {'valid': True, 'issues': []}

    def test_ready_legacy_null_row_cannot_replace_missing_component_scope(self):
        rows = [coverage(component=None)]
        self.assertFalse(coverage_inventory_matches(rows, self.scopes, 'SP'))
        report = inspect_coverage(bundle(rows), self.inventory, {}, self.mapping_evidence)
        self.assertFalse(report['passed'])
        self.assertIn({'uf': 'SP', 'stage': 'EI', 'component': 'Campo A'}, report['missing_recortes'])
        self.assertEqual(report['uninventoried_coverage_rows'][0]['component'], None)

    def test_ready_legacy_null_row_cannot_coexist_as_an_extra_scope(self):
        rows = [coverage(), coverage(component=None)]
        self.assertFalse(coverage_inventory_matches(rows, self.scopes, 'SP'))
        report = inspect_coverage(bundle(rows), self.inventory, {}, self.mapping_evidence)
        self.assertFalse(report['passed'])
        self.assertEqual(len([x for x in report['uninventoried_coverage_rows'] if x['uf']=='SP']), 1)

    def test_duplicate_scope_rows_fail_even_if_both_claim_ready(self):
        rows = [coverage(), coverage()]
        self.assertFalse(coverage_inventory_matches(rows, self.scopes, 'SP'))
        report = inspect_coverage(bundle(rows), self.inventory, {}, self.mapping_evidence)
        self.assertFalse(report['passed'])
        self.assertEqual(report['duplicate_coverage_rows'][0]['row_count'], 2)

    def test_source_ids_must_match_current_scope_inventory(self):
        rows = [coverage(source_ids=['other-source'])]
        report = inspect_coverage(bundle(rows), self.inventory, {}, self.mapping_evidence)
        self.assertFalse(report['passed'])
        self.assertEqual(report['coverage_source_inventory_mismatches'][0]['expected_source_ids'], ['sp-source'])

    def test_non_component_normative_scope_requires_documentary_records(self):
        normative = source(stage='EM', components=[], organization_type='non_component_normative')
        row = coverage(stage='EM', component=None)
        report = inspect_coverage(bundle([row], documentary=True), [normative], {}, self.mapping_evidence)
        self.assertNotIn({'uf': 'SP', 'stage': 'EM', 'component': None}, report['scopes_without_structured_learning'])
        empty = inspect_coverage({'coverage': [row], 'items': []}, [normative], {}, self.mapping_evidence)
        self.assertIn({'uf': 'SP', 'stage': 'EM', 'component': None}, empty['scopes_without_structured_learning'])


if __name__ == '__main__':
    unittest.main()
