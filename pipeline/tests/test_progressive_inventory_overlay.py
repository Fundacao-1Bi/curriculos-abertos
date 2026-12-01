import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from pipeline.progressive_inventory_overlay import apply_overlay, _canonical


def sha(value):
    return hashlib.sha256(value).hexdigest()


class OverlayTests(unittest.TestCase):
    def test_overlay_only_adds_candidate_bound_census_and_fails_closed(self):
        inventory = [{'id': 'sp', 'uf': 'SP', 'sha256': 'a' * 64, 'stages': ['EI']},
                     {'id': 'other', 'uf': 'TO', 'sha256': 'b' * 64}]
        census = [{'stage': 'EI', 'component': 'Campo', 'units': []}]
        candidate = {'sources': [dict(inventory[0], progressive_census=census), inventory[1]]}
        overlay = {'version': 'progressive-census-inventory-overlay/1', 'inventory_sha256': sha(_canonical(inventory)),
                   'sources': [{'source_id': 'sp', 'source_preimage_sha256': sha(_canonical(inventory[0])),
                                'progressive_census': census}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'overlay.json'
            def apply(value, selected=candidate, source_inventory=inventory):
                raw = _canonical(value)
                path.write_bytes(raw)
                return apply_overlay(tmp, path, sha(raw), source_inventory, selected)
            result, pin = apply(overlay)
            self.assertEqual(result[0]['progressive_census'], census)
            self.assertEqual(result[1], inventory[1])
            self.assertNotIn('progressive_census', inventory[0])
            self.assertEqual(pin['source_ids'], ['sp'])
            variants = [dict(overlay, inventory_sha256='0' * 64),
                        dict(overlay, sources=[dict(overlay['sources'][0], source_preimage_sha256='0' * 64)]),
                        dict(overlay, sources=[dict(overlay['sources'][0], delivery_role='complementary')]),
                        dict(overlay, sources=overlay['sources'] * 2)]
            for value in variants:
                with self.assertRaises(ValueError): apply(value)
            with self.assertRaises(ValueError): apply(overlay, {'sources': inventory})
            with self.assertRaises(ValueError): apply(overlay, {'sources': [dict(candidate['sources'][0], sha256='c' * 64), inventory[1]]})
            for left, right in ((True, 1), (1, 1.0)):
                modified = dict(overlay, sources=[dict(overlay['sources'][0], progressive_census=[{'value': left}])])
                altered = {'sources': [dict(inventory[0], progressive_census=[{'value': right}]), inventory[1]]}
                with self.assertRaises(ValueError): apply(modified, altered)
            with self.assertRaises(ValueError): apply_overlay(tmp, path, '0' * 64, inventory, candidate)


if __name__ == '__main__':
    unittest.main()
