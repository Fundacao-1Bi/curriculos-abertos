import copy
import json
import unittest
from pathlib import Path

from ms_ei_receipt_scope import (AGE_GROUPS, DELTA_PATH, DELTA_SHA, SOURCE,
                                 _sha, normalize_reviewed_age_groups)


class MsAgeGroupNormalizationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).resolve().parents[2]
        raw = (root / DELTA_PATH).read_bytes()
        if _sha(raw) != DELTA_SHA:
            raise AssertionError('reviewed delta pin changed')
        cls.delta = json.loads(raw)

    def input_items(self):
        items = [{'id': row['item_id'], 'source_id': SOURCE,
                  'positions': copy.deepcopy(row['after_positions']),
                  'text': 'unchanged', 'events': [{'result': 'pending'}]}
                 for row in self.delta['patch']]
        return items + [{'id': 'other', 'source_id': SOURCE, 'positions': [], 'text': 'preserve'}]

    def test_all_reviewed_positions_preserve_literal_header_and_other_fields(self):
        items = self.input_items(); original = copy.deepcopy(items)
        out = normalize_reviewed_age_groups(items, self.delta)
        self.assertEqual(items, original)
        counts = {value: 0 for value in AGE_GROUPS.values()}
        for before, after in zip(original[:-1], out[:-1]):
            original_header = before['positions'][0]['age_group']
            p = after['positions'][0]
            self.assertEqual(p['age_group'], AGE_GROUPS[original_header])
            self.assertEqual(p['age_label'], original_header)
            self.assertEqual(p['position_evidence']['excerpt'], original_header)
            counts[p['age_group']] += 1
            restored = copy.deepcopy(after)
            restored['positions'][0]['age_group'] = restored['positions'][0].pop('age_label')
            self.assertEqual(restored, before)
        self.assertEqual(counts, {'Bebês': 52, 'Crianças bem pequenas': 54, 'Crianças pequenas': 56})
        self.assertEqual(out[-1], original[-1])

    def test_missing_duplicate_and_drift_are_rejected(self):
        for change in (
            lambda rows: rows.pop(0),
            lambda rows: rows.append(copy.deepcopy(rows[0])),
            lambda rows: rows[0]['positions'][0].update(age_group='Bebês'),
            lambda rows: rows[0]['positions'][0]['position_evidence'].update(excerpt='other'),
        ):
            rows = self.input_items(); change(rows)
            with self.assertRaises(ValueError):
                normalize_reviewed_age_groups(rows, self.delta)


if __name__ == '__main__':
    unittest.main()
