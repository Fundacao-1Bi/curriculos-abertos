import copy
import importlib.util
import json
import unittest
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'docs/evidence/ro-ei-p74-p97-correction-20261105/prepare_unresolved_age_draft.py'
spec = importlib.util.spec_from_file_location('ro_unresolved_age_draft', PATH)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class UnresolvedAgeDraftTests(unittest.TestCase):
    def setUp(self):
        self.item = {'id': 'x', 'code': 'EI01', 'text': 'texto', 'parent_id': 'age1',
                     'positions': [{'stage': 'EI', 'age_group': 'grupo1', 'component': 'campo'}],
                     'editorial_note': None, 'source_context': {'printed_code_verbatim': 'EI01'},
                     'evidence': [{'page': 64}], 'review_events': [{'result': 'old'}]}
        self.finding = {'id': 'x', 'code': 'EI01', 'before_parent': 'age1', 'before_age': 'grupo1',
                        'after_parent': 'age2', 'after_age': 'grupo2', 'page': 64,
                        'before_sha256': m.digest(m.canonical(self.item))}

    def test_only_conflicting_age_parent_and_annotation_change(self):
        before = copy.deepcopy(self.item)
        after = m.postimage(self.item, self.finding)
        self.assertEqual(self.item, before)
        self.assertIsNone(after['parent_id']); self.assertIsNone(after['positions'][0]['age_group'])
        self.assertEqual(after['source_context']['unresolved_age_conflict']['physical_heading_age'], 'grupo2')
        after['parent_id'] = before['parent_id']; after['positions'][0]['age_group'] = before['positions'][0]['age_group']
        after['editorial_note'] = None; del after['source_context']['unresolved_age_conflict']
        self.assertEqual(after, before)

    def test_rejects_changed_preimage(self):
        altered = copy.deepcopy(self.item); altered['text'] = 'changed'
        with self.assertRaisesRegex(ValueError, 'preimage mismatch'): m.postimage(altered, self.finding)

    def test_existing_editorial_note_must_not_be_overwritten(self):
        altered = copy.deepcopy(self.item); altered['editorial_note'] = 'preserve'
        finding = {**self.finding, 'before_sha256': m.digest(m.canonical(altered))}
        with self.assertRaisesRegex(ValueError, 'editorial note'): m.postimage(altered, finding)

    def test_rejects_wrong_parent_or_multiple_positions_even_with_new_hash(self):
        for mutated in ({**self.item, 'parent_id': 'other'},
                        {**self.item, 'positions': self.item['positions'] * 2}):
            finding = {**self.finding, 'before_sha256': m.digest(m.canonical(mutated))}
            with self.assertRaisesRegex(ValueError, 'parent or positions'): m.postimage(mutated, finding)

    def test_existing_conflict_context_must_not_be_overwritten(self):
        altered = copy.deepcopy(self.item); altered['source_context']['unresolved_age_conflict'] = {'historic': True}
        finding = {**self.finding, 'before_sha256': m.digest(m.canonical(altered))}
        with self.assertRaisesRegex(ValueError, 'source conflict'): m.postimage(altered, finding)

    def test_registered_source_risk_binds_to_evidence_and_pdf(self):
        sources = json.loads((m.ROOT / 'data/manifests/north.json').read_bytes())
        source = next(x for x in sources if x['id'] == 'ro-rcro-ei')
        risk = next(x for x in source['critical_errors'] if x['id'] == 'ro-ei-age-heading-code-conflicts-p64-p97-p98')
        self.assertEqual(risk['source_sha256'], m.PINS['pdf'])
        self.assertEqual(m.digest((m.ROOT / risk['evidence']).read_bytes()), risk['evidence_sha256'])
        self.assertEqual(risk['evidence_sha256'], m.PINS['diagnostic'])
        self.assertEqual(risk['affected_item_count'], 19)

if __name__ == '__main__': unittest.main()
