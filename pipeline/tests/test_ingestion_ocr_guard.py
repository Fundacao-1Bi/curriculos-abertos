"""Transaction-scoped OCR guard compares all AM rows with the pinned base."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ingestion_ocr_guard import METHOD, SOURCE, verify_transaction_payload


class IngestionOCRGuardTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        key = 'am-em-p176-r1-biologia'; item_id = f'ca:{SOURCE}:section:{key}'
        review = json.dumps({'items': [{'item_id': item_id}]}).encode()
        (self.root/'review.json').write_bytes(review)
        self.item = {'id': item_id, 'source_id': SOURCE, 'structural_key': key,
                     'kind': 'objetivo_aprendizagem', 'evidence': [{'source_id': SOURCE, 'method': METHOD,
                     'ocr_reference_path': 'proof.json', 'geometry_review_path': 'review.json',
                     'geometry_review_sha256': hashlib.sha256(review).hexdigest()}]}
        self.source = {'id': SOURCE}
        self.payload = {'source': self.source, 'items': [{'payload': self.item, 'changed': True}]}

    def tearDown(self): self.temp.cleanup()
    def verify(self, payload=None): return verify_transaction_payload(payload or self.payload, self.root)

    @patch('ingestion_ocr_guard.verify_derived_ocr', return_value=True)
    def test_checks_expected_transaction_record(self, verifier):
        result = self.verify()
        self.assertEqual(result['checked_item_ids'], [self.item['id']]); self.assertEqual(result['changed_count'], 1)
        self.assertEqual(verifier.call_count, 1)

    @patch('ingestion_ocr_guard.verify_derived_ocr', return_value=True)
    def test_missing_or_changed_markers_fail_closed(self, _):
        for field in ('method', 'ocr_reference_path', 'geometry_review_path'):
            candidate = copy.deepcopy(self.payload); del candidate['items'][0]['payload']['evidence'][0][field]
            with self.subTest(field=field), self.assertRaises(ValueError): self.verify(candidate)
        for field, value in [('kind', 'secao_normativa'), ('structural_key', 'other'), ('id', 'other')]:
            candidate = copy.deepcopy(self.payload); candidate['items'][0]['payload'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): self.verify(candidate)
        # Even changing ID, kind, key and evidence together is not a bypass:
        # every new or modified AM record is checked against the base.
        candidate = copy.deepcopy(self.payload); item = candidate['items'][0]['payload']
        item.update(id='other', kind='habilidade', structural_key='other', evidence=[])
        with self.assertRaises(ValueError): self.verify(candidate)

    @patch('ingestion_ocr_guard.verify_derived_ocr', return_value=False)
    def test_geometry_proof_failure_aborts(self, _):
        with self.assertRaises(ValueError): self.verify()

    @patch('ingestion_ocr_guard.verify_derived_ocr', side_effect=AssertionError('legacy skill must not be checked'))
    def test_unchanged_area_skill_is_preserved(self, _):
        self.payload['items'] = [{'payload': {'id':'old', 'source_id':SOURCE, 'kind':'habilidade', 'evidence':[]}, 'changed':False}]
        self.assertEqual(self.verify()['checked_count'], 0)
        self.payload['items'][0]['changed'] = True
        with self.assertRaises(ValueError): self.verify()

    @patch('ingestion_ocr_guard.verify_derived_ocr', return_value=True)
    def test_duplicate_foreign_and_missing_comparison_fail(self, _):
        self.payload['items'].append(copy.deepcopy(self.payload['items'][0]))
        with self.assertRaises(ValueError): self.verify()
        self.payload['items'][1]['payload']['id'] = 'different'; self.payload['items'][1]['payload']['source_id'] = 'other'
        with self.assertRaises(ValueError): self.verify()
        self.payload['items'].pop(); del self.payload['items'][0]['changed']
        with self.assertRaises(ValueError): self.verify()

    @patch('ingestion_ocr_guard.verify_derived_ocr', return_value=True)
    def test_incomplete_reviewed_batch_fails(self, _):
        review={'items':[{'item_id':self.item['id']},{'item_id':'other-reviewed-item'}]}
        data=json.dumps(review).encode();(self.root/'review.json').write_bytes(data)
        self.item['evidence'][0]['geometry_review_sha256']=hashlib.sha256(data).hexdigest()
        with self.assertRaises(ValueError): self.verify()


if __name__ == '__main__': unittest.main()
