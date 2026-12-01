"""Focused checks for the review-only split; no DB, publication or file writes."""
import copy
import gzip
import importlib.util
import json
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location('df_page100_draft', HERE / 'build-page100-split-draft.py')
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)


class Page100DraftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        manifest = json.loads(MOD.MANIFEST.read_bytes())
        part = next(p for p in manifest['parts'] if p['kind'] == 'items' and p['path'].endswith('/items-00012.jsonl.gz'))
        with gzip.open(MOD.ROOT / part['path'], 'rt') as source:
            cls.item = next(row for line in source if (row := json.loads(line)).get('id') == MOD.OLD_ID)
        cls.cells = MOD.read_cells()

    def test_exact_split_preserves_original_and_separates_evidence(self):
        original = copy.deepcopy(self.item)
        rows = MOD.build_postimages(self.item, self.cells)
        self.assertEqual(self.item, original)
        self.assertEqual([row['text'] for row in rows], list(MOD.TEXTS))
        self.assertEqual([row['id'] for row in rows], [MOD.OLD_ID, MOD.NEW_ID])
        self.assertEqual([row['evidence'][0]['excerpt'] for row in rows], list(MOD.TEXTS))
        self.assertTrue(all(row['review_events'][0]['result'] == 'pending_documentary_review' for row in rows))
        self.assertTrue(all(row['review_events'][0]['at'] is None for row in rows))
        self.assertEqual(rows[0]['positions'], original['positions'])
        self.assertEqual(rows[1]['parent_id'], original['parent_id'])

    def test_rejects_preimage_and_cells_changed_or_reordered(self):
        bad_item = copy.deepcopy(self.item); bad_item['text'] += ' outro'
        with self.assertRaises(ValueError): MOD.build_postimages(bad_item, self.cells)
        with self.assertRaises(ValueError): MOD.build_postimages(self.item, list(reversed(self.cells)))
        bad_cells = copy.deepcopy(self.cells); bad_cells[1]['bullet'] = True
        with self.assertRaises(ValueError): MOD.build_postimages(self.item, bad_cells)
        bad_cells = copy.deepcopy(self.cells); bad_cells[1]['bbox'][1] = bad_cells[0]['bbox'][1]
        with self.assertRaises(ValueError): MOD.build_postimages(self.item, bad_cells)


if __name__ == '__main__': unittest.main()
