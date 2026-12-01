import os
import tempfile
import unittest
from pathlib import Path

from receipt_claim import ClaimError
from receipt_workspace import ReceiptWorkspace


class ReceiptWorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name).resolve()
        self.run = 'qa-fixture-123'
        self.run_dir = self.root / 'var' / 'jobs' / self.run
        self.run_dir.mkdir(parents=True, mode=0o700)
        self.workspace = self.run_dir / 'receipt-workspace'
        self.workspace.mkdir(mode=0o700)
        info = self.workspace.stat()
        self.record = {'id': self.run, 'root': str(self.root), 'status': 'running', 'resources': [
            {'kind': 'receipt-workspace', 'path': str(self.workspace), 'owned': True,
             'status': 'created', 'disposition': 'retain',
             'metadata': {'device': str(info.st_dev), 'inode': str(info.st_ino)}}]}

    def tearDown(self): self.temp.cleanup()

    def test_pins_registered_workspace(self):
        with ReceiptWorkspace(self.root, self.run, self.record) as workspace:
            self.assertEqual(workspace.root, self.workspace)
            workspace.verify()

    def test_refuses_unregistered_or_replaced_workspace(self):
        with self.assertRaises(ClaimError): ReceiptWorkspace(self.root, self.run, {**self.record, 'resources': []})
        with ReceiptWorkspace(self.root, self.run, self.record) as workspace:
            self.workspace.rename(self.run_dir / 'saved')
            self.workspace.mkdir(mode=0o700)
            with self.assertRaises(ClaimError): workspace.verify()
        with self.assertRaises(ClaimError): ReceiptWorkspace(self.root, self.run, self.record)

    def test_refuses_symlink_or_other_run(self):
        self.workspace.rename(self.run_dir / 'saved')
        os.symlink(self.run_dir / 'saved', self.workspace)
        with self.assertRaises((ClaimError, OSError)): ReceiptWorkspace(self.root, self.run, self.record)
        with self.assertRaises(ClaimError): ReceiptWorkspace(self.root, '../other', self.record)

    def test_requires_owned_retained_created_identity(self):
        for field, value in [('owned', False), ('disposition', 'disposable'), ('status', 'planned')]:
            row = dict(self.record['resources'][0], **{field: value})
            with self.subTest(field=field), self.assertRaises(ClaimError):
                ReceiptWorkspace(self.root, self.run, {**self.record, 'resources': [row]})
        with self.assertRaises(ClaimError):
            ReceiptWorkspace(self.root, self.run, {**self.record, 'resources': self.record['resources'] * 2})

    def test_refuses_privacy_change_after_open(self):
        for path in (self.run_dir, self.workspace):
            with self.subTest(path=path), ReceiptWorkspace(self.root, self.run, self.record) as workspace:
                path.chmod(0o755)
                with self.assertRaises(ClaimError): workspace.verify()
                path.chmod(0o700)


if __name__ == '__main__': unittest.main()
