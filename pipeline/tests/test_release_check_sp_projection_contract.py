"""SP stage projections must retain the audited primary-census denominator."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ingest import ROOT, load_sources
from release_check import SCOPE_PART_MAP_PATH, load_scope_part_mappings


class SaoPauloProjectionContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inventory = load_sources()
        cls.original = json.loads(SCOPE_PART_MAP_PATH.read_text())

    def evaluate(self, report, inventory=None):
        with tempfile.TemporaryDirectory(dir=ROOT / 'var') as directory:
            path = Path(directory) / 'scope-map.json'
            path.write_text(json.dumps(report, ensure_ascii=False))
            with patch('release_check.SCOPE_PART_MAP_PATH', path):
                return load_scope_part_mappings(self.inventory if inventory is None else inventory)[1]

    def test_current_projection_set_matches_primary_censuses(self):
        result = self.evaluate(copy.deepcopy(self.original))
        self.assertTrue(result['valid'], result['issues'])

    def test_removed_lp_overlap_fails_even_if_reported_count_is_adjusted(self):
        report = copy.deepcopy(self.original)
        report['explicit_scope_mappings'] = [entry for entry in report['explicit_scope_mappings']
            if not (entry.get('source_id') == 'sp-curriculo-em-isbn'
                and entry.get('normative_part') == 'Formação Geral Básica — Linguagens e suas Tecnologias'
                and entry.get('component') == 'Língua Portuguesa')]
        report['summary']['explicit_scope_mappings'] -= 1
        result = self.evaluate(report)
        self.assertFalse(result['valid'])
        self.assertIn('scope_component_sp_projection_partition_incomplete',
            {issue['issue'] for issue in result['issues']})

    def test_changed_em_label_count_is_rejected_against_primary_census(self):
        report = copy.deepcopy(self.original)
        for entry in report['explicit_scope_mappings']:
            if (entry.get('source_id') == 'sp-curriculo-em-isbn'
                    and entry.get('normative_part') == 'Formação Geral Básica — Linguagens e suas Tecnologias'):
                entry['census_code_family_counts']['EM13LP'] = 86
        result = self.evaluate(report)
        self.assertFalse(result['valid'])
        self.assertIn('scope_component_sp_em_overlap_census_binding_mismatch',
            {issue['issue'] for issue in result['issues']})

    def test_missing_fifth_ei_field_denominator_is_rejected(self):
        report = copy.deepcopy(self.original)
        inventory = copy.deepcopy(self.inventory)
        source = next(source for source in inventory if source.get('id') == 'sp-curriculo-eief-isbn')
        evidence = next(entry for entry in source['stage_component_inventory_evidence']
            if entry.get('stage') == 'EI' and 'Espaços, tempos, quantidades, relações e transformações' in entry.get('components', []))
        del evidence['census_organizer_rows']
        result = self.evaluate(report, inventory)
        self.assertFalse(result['valid'])
        self.assertIn('scope_component_sp_ei_census_denominator_mismatch',
            {issue['issue'] for issue in result['issues']})


if __name__ == '__main__':
    unittest.main()
