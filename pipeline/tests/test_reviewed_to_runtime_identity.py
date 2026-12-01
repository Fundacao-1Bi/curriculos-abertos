import unittest
from pathlib import Path
from unittest.mock import patch

import reviewed_to_runtime_identity as identity


class RuntimeIdentityTests(unittest.TestCase):
    def test_workspace_venv_manifest_is_stable_and_traced(self):
        root = Path(__file__).resolve().parents[2]
        actual = identity.capture(root)
        self.assertEqual(actual, identity.capture(root))
        self.assertEqual(actual['venv'], str(root / 'var/venv-pipeline'))
        self.assertGreater(actual['distribution_count'], 0)
        for field in ('executable_sha256', 'pyvenv_cfg_sha256', 'distribution_manifests_sha256'):
            self.assertRegex(actual[field], r'^[a-f0-9]{64}$')

    def test_different_interpreter_prefix_is_rejected(self):
        root = Path(__file__).resolve().parents[2]
        with patch.object(identity.sys, 'prefix', str(root)):
            with self.assertRaisesRegex(ValueError, 'not the registered workspace venv'):
                identity.capture(root)
