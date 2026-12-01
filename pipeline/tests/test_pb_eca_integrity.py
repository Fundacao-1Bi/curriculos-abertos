import unittest
from pipeline.pb_eca_integrity import external_parent_ids


class PbEcaIntegrityTest(unittest.TestCase):
    def test_new_and_changed_items_cannot_hide_foreign_or_missing_parents(self):
        existing = {'local-parent', 'existing-item', 'new-item'}
        required = external_parent_ids({'local-parent'}, [
            {'id': 'existing-item', 'parent_id': 'forged-parent'},
            {'id': 'new-item', 'parent_id': 'local-parent'},
        ], existing)
        self.assertEqual(required, {'forged-parent'})
        self.assertEqual(required - {'national-parent'}, {'forged-parent'})

    def test_parent_fields_fail_closed(self):
        for bad in ('', 42, [], {}):
            with self.subTest(parent=bad), self.assertRaises(ValueError):
                external_parent_ids(set(), [{'parent_id': bad}], {'local'})


if __name__ == '__main__': unittest.main()
