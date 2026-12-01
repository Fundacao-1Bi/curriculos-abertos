"""Source-component aliases require exact current manifest and evidence pins."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release_check import ROOT, load_scope_part_mappings


class ComponentAliasEvidence(unittest.TestCase):
    def setUp(self):
        artifact = ROOT / 'pipeline/runtime.py'
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        evidence_path = 'pipeline/runtime.py'
        evidence = {
            'stage': 'EI', 'components': ['Campo A'],
            'source_component_labels': ['CAMPO A'], 'source_pages': [1],
            'excerpt': 'CAMPO A', 'scope_note': 'Exact source field header.',
            'artifact_sha256': digest, 'evidence_source': evidence_path,
            'evidence_source_sha256': digest,
        }
        self.source = {
            'id': 'sp-fixture', 'uf': 'SP', 'stages': ['EI'], 'components': ['Campo A'],
            'stage_component_inventory': {'EI': ['Campo A']}, 'normative_parts': ['Fixture part'],
            'mandatory': True, 'sha256': digest, 'local_path': 'pipeline/runtime.py',
            'stage_component_inventory_evidence': [evidence],
            'stage_component_position_aliases': [{
                'stage': 'EI', 'source_component_label': 'CAMPO A',
                'canonical_component': 'Campo A', 'stage_component_inventory_evidence_index': 0,
            }],
        }
        self.report = {
            'format': 'release-coverage-source-part-map/1.1', 'actor_type': 'automated',
            'actor_id': 'fixture', 'method': 'isolated fixture',
            'scope': {'audited_source_ids': ['sp-fixture'], 'additional_no_structure_section_source_ids': ['sp-fixture']},
            'source_verifications': [{'source_id': 'sp-fixture', 'declared_sha256': digest, 'actual_sha256': digest, 'actual_pdf_pages': 1}],
            'safe_mappings': [], 'explicit_scope_mappings': [],
            'unsafe_or_unmapped_candidates': [{'source_id': 'sp-fixture', 'normative_part': 'Fixture part'}],
            'position_aliases': [{
                'source_id': 'sp-fixture', 'source_sha256': digest, 'stage': 'EI',
                'source_component_label': 'CAMPO A', 'canonical_component': 'Campo A',
                'stage_component_inventory_evidence_index': 0, 'source_pages': [1],
                'excerpt': 'CAMPO A', 'scope_note': 'Exact source field header.',
                'mapping_kind': 'exact_source_component_label_alias',
            }],
            'summary': {'audited_sources': 1, 'audited_normative_parts': 1,
                        'safe_exact_whole_part_mappings': 0, 'explicit_scope_mappings': 0,
                        'unsafe_or_unmapped_candidates': 1, 'component_position_aliases': 1},
        }

    def evaluate(self, report=None, source=None):
        report = self.report if report is None else report
        source = self.source if source is None else source
        with tempfile.TemporaryDirectory(dir=ROOT / 'var') as directory:
            path = Path(directory) / 'scope-map.json'
            path.write_text(json.dumps(report))
            with patch('release_check.SCOPE_PART_MAP_PATH', path):
                return load_scope_part_mappings([source])

    def test_exact_alias_is_accepted_only_when_both_pins_match(self):
        mappings, evidence = self.evaluate()
        self.assertTrue(evidence['valid'], evidence['issues'])
        self.assertEqual(mappings, {})

    def test_changed_primary_label_or_page_anchor_is_rejected(self):
        report = copy.deepcopy(self.report)
        report['position_aliases'][0]['source_component_label'] = 'CAMPO B'
        _, evidence = self.evaluate(report)
        self.assertFalse(evidence['valid'])
        self.assertIn('scope_component_position_alias_not_in_manifest', {row['issue'] for row in evidence['issues']})

    def test_missing_alias_or_invalid_target_cannot_become_ready(self):
        report = copy.deepcopy(self.report)
        report['position_aliases'] = []
        report['summary']['component_position_aliases'] = 0
        _, evidence = self.evaluate(report)
        self.assertFalse(evidence['valid'])
        self.assertIn('scope_component_position_alias_partition_incomplete', {row['issue'] for row in evidence['issues']})
        source = copy.deepcopy(self.source)
        source['stage_component_position_aliases'][0]['canonical_component'] = 'Out of inventory'
        _, evidence = self.evaluate(source=source)
        self.assertFalse(evidence['valid'])
        self.assertIn('manifest_component_position_alias_outside_inventory', {row['issue'] for row in evidence['issues']})


if __name__ == '__main__':
    unittest.main()
