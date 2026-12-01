"""Bounded fixtures for the explicit source-specific URL attestation."""
import copy
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_official_attestation import verify_official_url_attestation, _page_cites_url


class OfficialAttestationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        source_file = self.root / 'source.pdf'
        source_file.write_bytes(b'fixed local source bytes')
        self.url = 'https://sites.google.com/view/state/curriculum'
        authority = self.root / 'authority.pdf'
        doc = pymupdf.open()
        doc.new_page().insert_text((50, 50), self.url)
        doc.save(authority)
        doc.close()
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        self.source = {'id': 'state-source', 'sha256': digest(source_file), 'local_path': 'source.pdf',
                       'official_url': self.url, 'artifact_url': 'https://drive.google.com/file/id'}
        capture = self.root / 'landing.html'
        capture.write_text('<a href="https://drive.google.com/file/id">Document</a>')
        self.inventory = {'id': 'state-source', 'official_url_attestation': {
            'source_id': 'state-source', 'source_sha256': self.source['sha256'],
            'official_url': self.url, 'artifact_url': self.source['artifact_url'],
            'method': 'authority reference reviewed', 'reviewer': 'automated reviewer',
            'reviewed_on': '2026-11-05',
            'landing_capture': {'url': self.url, 'local_path': 'landing.html', 'sha256': digest(capture)},
            'authority': {'url': 'https://education.gov.br/official-document', 'local_path': 'authority.pdf',
                          'sha256': digest(authority), 'page': 1}}}

    def tearDown(self):
        self.temp.cleanup()

    def check(self):
        return verify_official_url_attestation(self.source, self.inventory, self.root)

    def test_valid_explicit_attestation(self):
        self.assertTrue(self.check())

    def test_wrong_source_url_artifact_or_pins_fail(self):
        for key, replacement in [('source_id', 'other'), ('source_sha256', '0' * 64),
                                 ('official_url', self.url + '/other'),
                                 ('artifact_url', 'https://drive.google.com/file/other')]:
            with self.subTest(key=key):
                before = self.inventory['official_url_attestation'][key]
                self.inventory['official_url_attestation'][key] = replacement
                self.assertFalse(self.check())
                self.inventory['official_url_attestation'][key] = before
        self.source['official_url'] += '/other'
        self.assertFalse(self.check())

    def test_authority_must_be_government_and_page_really_cite_exact_url(self):
        evidence = self.inventory['official_url_attestation']['authority']
        for url in ['https://government.gov.br.evil.test/document', 'https://gov.br@evil.test/doc',
                    'http://education.gov.br/document', 'https://sites.google.com/view/another']:
            with self.subTest(url=url):
                old = evidence['url']
                evidence['url'] = url
                self.assertFalse(self.check())
                evidence['url'] = old
        evidence['page'] = 2
        self.assertFalse(self.check())
        evidence['page'] = 1
        self.source['official_url'] = self.url.replace('/curriculum', '/other')
        self.inventory['official_url_attestation']['official_url'] = self.source['official_url']
        self.assertFalse(self.check())

    def test_missing_capture_tampering_or_outside_path_fails(self):
        for key in ('method', 'reviewer', 'reviewed_on'):
            att = self.inventory['official_url_attestation']
            value = att.pop(key)
            self.assertFalse(self.check())
            att[key] = value
        evidence = self.inventory['official_url_attestation']['authority']
        for path in ('../outside.pdf', str(self.root / 'authority.pdf'), 'missing.pdf'):
            old = evidence['local_path']
            evidence['local_path'] = path
            self.assertFalse(self.check())
            evidence['local_path'] = old
        (self.root / 'source.pdf').write_bytes(b'changed')
        self.assertFalse(self.check())

    def test_landing_capture_must_bind_url_and_exact_artifact(self):
        capture = self.inventory['official_url_attestation']['landing_capture']
        capture['url'] = self.url + '/other'
        self.assertFalse(self.check())
        capture['url'] = self.url
        (self.root / 'landing.html').write_text('<a href="https://drive.google.com/file/other">other</a>')
        self.assertFalse(self.check())
        capture['sha256'] = hashlib.sha256((self.root / 'landing.html').read_bytes()).hexdigest()
        self.assertFalse(self.check())

    def test_page_match_rejects_prefixes_and_other_urls(self):
        self.assertTrue(_page_cites_url('Reference: '+self.url+' end', self.url))
        self.assertFalse(_page_cites_url('Reference: '+self.url+'-other', self.url))
        self.assertFalse(_page_cites_url('Reference: https://evil.test/'+self.url, self.url))
        self.assertTrue(_page_cites_url('https://sites.google.com/view/state/\ncurriculum', self.url))

    def test_missing_attestation_never_grants_shared_host(self):
        self.inventory.pop('official_url_attestation')
        self.assertFalse(self.check())


class OfficialAttestationIntegrationTest(unittest.TestCase):
    def test_gate_accepts_only_cited_specific_url(self):
        from pipeline.tests import test_progressive_delivery as fixtures
        fixture = fixtures.ProgressiveDelivery('runTest')
        fixture.setUp()
        try:
            source = fixture.sources[0]
            inventory = fixture.inventory[0]
            url = 'https://sites.google.com/view/state/curriculum'
            source['official_url'] = url
            source['artifact_url'] = 'https://drive.google.com/file/id'
            authority_path = fixture.root / 'authority.pdf'
            doc = pymupdf.open()
            doc.new_page().insert_text((50, 50), url)
            doc.save(authority_path)
            doc.close()
            landing_path = fixture.root / 'landing.html'
            landing_path.write_text('<a href="https://drive.google.com/file/id">Document</a>')
            inventory['official_url_attestation'] = {
                'source_id': source['id'], 'source_sha256': source['sha256'],
                'official_url': url, 'artifact_url': source['artifact_url'],
                'method': 'fixture', 'reviewer': 'automated fixture', 'reviewed_on': '2026-11-05',
                'landing_capture': {'url': url, 'local_path': 'landing.html',
                                    'sha256': hashlib.sha256(landing_path.read_bytes()).hexdigest()},
                'authority': {'url': 'https://education.gov.br/doc', 'local_path': 'authority.pdf',
                              'sha256': hashlib.sha256(authority_path.read_bytes()).hexdigest(), 'page': 1}}
            self.assertTrue(fixture.evaluate()['passed'])
            inventory['official_url_attestation']['source_id'] = 'different-source'
            report = fixture.evaluate()
            self.assertFalse(report['passed'])
            identity = next(check for check in report['checks'] if check['id'] == 'DAT-01/DAT-02/DAT-05')
            self.assertTrue(any(e['issue'] == 'official_source_url_missing'
                                for e in identity['details']['errors']))
        finally:
            fixture.tearDown()


if __name__ == '__main__':
    unittest.main()
