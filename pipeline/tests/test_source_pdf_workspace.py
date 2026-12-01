import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_pdf_workspace import manifest_pdf_path, prepare_work_pdf, run_ocr


class SourcePdfWorkspaceTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.raw = self.root / 'data/raw/SE/example.pdf'
        self.raw.parent.mkdir(parents=True)
        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72, 72), 'Curriculo de teste')
            pdf.save(self.raw)
        self.bytes = self.raw.read_bytes()
        self.source = {'id': 'se-example', 'uf': 'SE', 'stages': ['EM'],
                       'local_path': str(self.raw.relative_to(self.root)),
                       'sha256': hashlib.sha256(self.bytes).hexdigest(), 'bytes': len(self.bytes)}
        self.manifest = self.root / 'data/bundles/test.manifest.json'
        self.manifest.parent.mkdir(parents=True)
        content = json.dumps({'sources': [self.source]}).encode()
        self.manifest.write_bytes(content)
        self.manifest_sha = hashlib.sha256(content).hexdigest()

    def prepare(self, job='review-one', **options):
        return prepare_work_pdf(self.root, self.manifest, self.manifest_sha,
                                self.source['id'], job, **options)

    def test_review_edit_does_not_affect_manifest_pdf_or_later_work(self):
        work, _ = self.prepare()
        protected = manifest_pdf_path(self.root, self.source)
        self.addCleanup(protected.parent.chmod, 0o700)
        self.assertEqual(protected.stat().st_mode & 0o777, 0o444)
        self.assertEqual(protected.parent.stat().st_mode & 0o777, 0o555)
        self.assertNotEqual(work.stat().st_ino, protected.stat().st_ino)
        self.assertNotEqual(self.raw.stat().st_ino, protected.stat().st_ino)
        work.write_bytes(b'annotated copy')
        self.raw.write_bytes(b'changed historical path')
        later, _ = self.prepare('review-two')
        self.assertEqual(later.read_bytes(), self.bytes)
        self.assertEqual(protected.read_bytes(), self.bytes)
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(work.read_bytes(), b'annotated copy')

    def test_corrupt_legacy_pdf_requires_explicit_exact_recovery(self):
        self.raw.write_bytes(b'%PDF-incorrect')
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            self.prepare()
        self.assertEqual(manifest_pdf_path(self.root, self.source), self.raw)
        alternate = self.raw.with_name('recovered.pdf')
        alternate.write_bytes(self.bytes)
        work, _ = self.prepare('recovery', recovered_copy=alternate)
        self.addCleanup(manifest_pdf_path(self.root, self.source).parent.chmod, 0o700)
        self.assertEqual(work.read_bytes(), self.bytes)
        self.assertEqual(self.raw.read_bytes(), b'%PDF-incorrect')

    def test_manifest_and_source_must_be_pinned(self):
        self.manifest.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'Manifest SHA-256 mismatch'):
            self.prepare()
        self.assertFalse((self.root / 'var').exists())

    def test_corrupt_protected_pdf_does_not_fall_back_to_the_raw_copy(self):
        self.prepare()
        protected = manifest_pdf_path(self.root, self.source)
        self.addCleanup(protected.parent.chmod, 0o700)
        protected.chmod(0o644)
        protected.write_bytes(b'%PDF-incorrect')
        protected.chmod(0o444)
        self.assertEqual(self.raw.read_bytes(), self.bytes)
        self.assertEqual(manifest_pdf_path(self.root, self.source), protected)
        with self.assertRaisesRegex(ValueError, 'identity mismatch'):
            self.prepare('corrupt-protected')

    @patch('ocr.ocr_page')
    def test_ocr_uses_exact_work_pdf_and_rejects_a_changed_copy(self, engine):
        work, source = self.prepare('ocr-one', purpose='ocr')
        self.addCleanup(manifest_pdf_path(self.root, self.source).parent.chmod, 0o700)
        engine.side_effect = lambda page, src, number: {'text': page.get_text().strip(),
                                                         'artifact_sha256': src['sha256'], 'page': number}
        output = run_ocr(work, source, [1, 1])
        self.assertEqual(json.loads(output.read_text()), {'text': 'Curriculo de teste',
                                                          'artifact_sha256': source['sha256'], 'page': 1})
        engine.assert_called_once()
        work.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'no longer matches'):
            run_ocr(work, source, [1])
        engine.assert_called_once()


if __name__ == '__main__':
    unittest.main()
