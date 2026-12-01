import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('audit_unmarked', Path(__file__).with_name('audit_unmarked_table_cells.py'))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def line(text):
    return {'text': text}


class RowTriageTest(unittest.TestCase):
    def test_flags_only_third_unmarked_cell_when_both_neighbors_start_with_marker(self):
        self.assertEqual(audit.candidates_for_row([[line('• first')], [line('\uf0b7second')], [line('unmarked')]]), [2])

    def test_does_not_claim_anomaly_for_three_markers_or_missing_neighbor(self):
        self.assertEqual(audit.candidates_for_row([[line('• a')], [line('• b')], [line('• c')]]), [])
        self.assertEqual(audit.candidates_for_row([[line('• a')], [], [line('continuation')]]), [])

    def test_not_a_general_unmarked_cell_detector(self):
        self.assertEqual(audit.candidates_for_row([[line('unmarked')], [line('unmarked')], [line('• marker')]]), [])


if __name__ == '__main__':
    unittest.main()
