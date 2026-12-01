import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ingest import write_json


class ManagedCoverageWriteTests(unittest.TestCase):
    def test_exclusive_success_and_destination_collision(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'CURRICULOS_QA_EXCLUSIVE_OUTPUT':'1'}):
            path=Path(directory)/'report.json'
            write_json(path, {'ready':False})
            self.assertEqual(path.read_text(), '{"ready":false}')
            with self.assertRaises(FileExistsError):
                write_json(path, {'ready':True})
            self.assertEqual(path.read_text(), '{"ready":false}')
            self.assertTrue(Path(str(path)+'.tmp').is_file(), 'failed write remains available for adjudication')

    def test_dangling_temp_symlink_is_never_followed(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {'CURRICULOS_QA_EXCLUSIVE_OUTPUT':'1'}):
            root=Path(directory); path=root/'report.json'; victim=root/'victim'
            Path(str(path)+'.tmp').symlink_to(victim)
            with self.assertRaises(FileExistsError):
                write_json(path, {'ready':True})
            self.assertFalse(victim.exists())
            self.assertFalse(path.exists())


if __name__=='__main__':
    unittest.main()
