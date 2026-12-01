"""Integral readiness must not hide a known critical source finding."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import release_check


class IntegralCriticalSourceTests(unittest.TestCase):
    def test_inventory_and_bundled_critical_findings_block_check_and_scope(self):
        source = {'id': 'fixture-al', 'uf': 'AL', 'mandatory': True,
                  'stages': ['EI'], 'components': ['Campo'], 'normative_parts': []}
        bundle = {'id': 'fixture', 'sources': [copy.deepcopy(source)], 'items': [],
                  'relations': [], 'coverage': [], 'verification': {'samples': []}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.json'
            path.write_text('{}')
            def run(inventory):
                with patch.object(release_check, 'load_scope_part_mappings',
                                  return_value=({}, {'valid': True, 'issues': []})), \
                     patch.object(release_check, 'applicability_evidence_issues', return_value=[]):
                    return release_check.evaluate(bundle, path, inventory, as_of='2026-11-05')
            clean = run([copy.deepcopy(source)])
            self.assertEqual(next(c for c in clean['checks'] if c['id'] == 'DAT-02/SOURCE-CRITICAL')['status'], 'passed')
            risk = copy.deepcopy(source)
            risk['critical_errors'] = [{'id': 'document-conflict'}]
            report = run([risk])
            self.assertEqual(next(c for c in report['checks'] if c['id'] == 'DAT-02/SOURCE-CRITICAL')['status'], 'failed')
            row = next(row for row in report['scope_readiness'] if row['uf'] == 'AL')
            self.assertIn('source_critical_errors', row['issues'])
            self.assertFalse(row['ready'])
            self.assertFalse(next(row for row in report['coverage'] if row['uf'] == 'AL')['ready'])
            bundle['sources'][0]['critical_errors'] = ['known bundled finding']
            report = run([source])
            self.assertEqual(next(c for c in report['checks'] if c['id'] == 'DAT-02/SOURCE-CRITICAL')['status'], 'failed')
            self.assertIn('source_critical_errors', next(row for row in report['scope_readiness'] if row['uf'] == 'AL')['issues'])


if __name__ == '__main__':
    unittest.main()
