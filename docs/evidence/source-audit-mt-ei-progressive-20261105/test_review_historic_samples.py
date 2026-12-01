import copy
import importlib.util
import json
from pathlib import Path
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('mt_historic_samples', HERE / 'review_historic_samples.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class HistoricSampleReviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.values = [json.loads((module.ROOT / name).read_bytes()) for name in module.PINS]

    def test_all_affected_are_candidates_not_accepted(self):
        report = module.review(*self.values)
        self.assertEqual(report['sample_count'], 23)
        self.assertEqual(report['accepted_samples'], 0)
        self.assertTrue(all(row['status'] == 'candidate_pending_successor_revalidation' for row in report['rows']))

    def test_rejects_sample_code_page_and_source_drift(self):
        for field, value in [('code', 'EI99XX99'), ('page', 9999), ('source_id', 'other')]:
            manifest, delta, proof, relations = copy.deepcopy(self.values)
            ids = {c['id'] for c in delta['changes']}
            sample = next(s for s in manifest['verification']['samples'] if s.get('item_id') in ids)
            sample[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                module.review(manifest, delta, proof, relations)

    def test_rejects_text_and_header_substitution_even_with_postimage_hash_rewritten(self):
        for change_kind in ['text', 'header']:
            manifest, delta, proof, relations = copy.deepcopy(self.values)
            ids = {s['item_id'] for s in manifest['verification']['samples'] if s.get('item_id')}
            change = next(c for c in delta['changes'] if c['id'] in ids)
            after = change['after']
            if change_kind == 'text':
                after['text'] += ' alterado'
            else:
                after['positions'][0]['position_evidence']['excerpt'] = 'outro cabeçalho'
            change['after_sha256'] = module.object_hash(after)
            with self.subTest(change_kind=change_kind), self.assertRaises(ValueError):
                module.review(manifest, delta, proof, relations)

    def test_rejects_missing_or_duplicate_targets(self):
        manifest, delta, proof, relations = copy.deepcopy(self.values)
        delta['changes'][-1] = copy.deepcopy(delta['changes'][0])
        with self.assertRaises(ValueError):
            module.review(manifest, delta, proof, relations)

    def test_rejects_relation_target_drift(self):
        manifest, delta, proof, relations = copy.deepcopy(self.values)
        ids = {s['item_id'] for s in manifest['verification']['samples'] if s.get('item_id')}
        relation = next(r for r in relations['all_relations_with_mt_member_or_evidence']
                        if any(m.get('item_id') in ids for m in r['members']))
        next(m for m in relation['members'] if m['role'] == 'target')['item_id'] = 'ca:br-bncc-2018:wrong'
        with self.assertRaises(ValueError):
            module.review(manifest, delta, proof, relations)

if __name__ == '__main__':
    unittest.main()
