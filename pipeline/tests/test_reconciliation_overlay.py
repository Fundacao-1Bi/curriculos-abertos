"""Candidate receipt overlays override exact targets and inherit all others."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ingest import reconciliation_record_path


class ReconciliationOverlay(unittest.TestCase):
    def test_overlay_target_wins_and_unlisted_sources_inherit_active_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            active = root / 'data/manifests/reconciliation'
            overlay = root / 'var/jobs/candidate/reconciliation'
            active.mkdir(parents=True)
            overlay.mkdir(parents=True)
            target_active = active / 'sp-target.json'
            target_overlay = overlay / 'sp-target.json'
            inherited = active / 'other-source.json'
            target_active.write_text('active')
            target_overlay.write_text('overlay')
            inherited.write_text('inherited')
            with patch('ingest.ROOT', root):
                self.assertEqual(reconciliation_record_path('sp-target', overlay), target_overlay)
                self.assertEqual(reconciliation_record_path('other-source', overlay), inherited)
            self.assertEqual(target_active.read_text(), 'active')

    def test_absent_overlay_target_falls_back_without_creating_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            active = root / 'data/manifests/reconciliation'
            overlay = root / 'var/jobs/candidate/reconciliation'
            active.mkdir(parents=True)
            overlay.mkdir(parents=True)
            active_receipt = active / 'outside-source.json'
            active_receipt.write_text('active')
            with patch('ingest.ROOT', root):
                resolved = reconciliation_record_path('outside-source', overlay)
            self.assertEqual(resolved, active_receipt)
            self.assertFalse((overlay / 'outside-source.json').exists())


if __name__ == '__main__':
    unittest.main()
