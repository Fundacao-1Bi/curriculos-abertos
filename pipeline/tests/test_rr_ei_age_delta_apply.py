import copy
import json
import unittest
from pathlib import Path

from rr_ei_age_delta_apply import _canonical, _hash, _transform, apply_source

ROOT = Path(__file__).resolve().parents[2]
DELTA = ROOT / 'docs/evidence/source-audit-rr/progressive-20261105/rr-ei-age-label-source-delta-20261105.json'
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'

class AgeDeltaTests(unittest.TestCase):
    def setUp(self):
        self.delta = json.loads(DELTA.read_bytes())
        self.items = [copy.deepcopy(c['before']) for c in self.delta['changes']]

    def test_reviewed_preimages_preserve_every_other_field_and_input(self):
        original = copy.deepcopy(self.items)
        result = _transform(self.items, self.delta, 32)
        self.assertEqual(result, [c['after'] for c in self.delta['changes']])
        self.assertEqual(self.items, original)
        result[0]['positions'][0]['age_label'] = 'modified'
        self.assertEqual(self.items, original)

    def test_changed_base_duplicate_and_missing_rejected(self):
        for mutation in ('text', 'event', 'duplicate', 'missing', 'foreign'):
            items = copy.deepcopy(self.items)
            if mutation == 'text': items[0]['text'] += '!'
            if mutation == 'event': items[0]['review_events'][0]['result'] = 'different'
            if mutation == 'duplicate': items[-1] = copy.deepcopy(items[0])
            if mutation == 'missing': items.pop()
            if mutation == 'foreign': items[0]['source_id'] = 'br'
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): _transform(items, self.delta, 32)

    def test_postimage_mutations_rejected_even_if_hash_recomputed(self):
        for mutation in ('evidence', 'age', 'event', 'extra'):
            delta = copy.deepcopy(self.delta); change = delta['changes'][0]; after = change['after']
            if mutation == 'evidence': after['positions'][0]['age_evidence'][0]['page'] = 1
            if mutation == 'age': after['positions'][0]['age_min_months'] = True
            if mutation == 'event': after['review_events'][-1]['actor_type'] = 'human'
            if mutation == 'extra': after['text'] += '!'
            change['after_sha256'] = _hash(_canonical(after))
            with self.subTest(mutation=mutation), self.assertRaises(ValueError): _transform(self.items, delta, 32)

    def test_public_entry_rejects_unpinned_bytes_before_applying(self):
        with self.assertRaisesRegex(ValueError, 'not pinned'):
            apply_source(self.items, MANIFEST.read_bytes(), DELTA.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, 'not pinned'):
            apply_source(self.items, MANIFEST.read_bytes() + b' ', DELTA.read_bytes())

if __name__ == '__main__': unittest.main()
