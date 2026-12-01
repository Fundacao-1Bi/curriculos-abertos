"""Small negative controls for common-base acceptance preservation; no database."""
import gzip
import hashlib
import importlib.util
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('verify_common_base_sp',
    Path(__file__).resolve().parents[1] / 'scripts/verify-common-base-sp.py')
CHECK = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CHECK)
REFRESH_SPEC = importlib.util.spec_from_file_location('refresh_common_base_sp',
    Path(__file__).resolve().parents[1] / 'scripts/refresh-common-base-sp.py')
REFRESH = importlib.util.module_from_spec(REFRESH_SPEC)
REFRESH_SPEC.loader.exec_module(REFRESH)


class CommonBaseSpTests(unittest.TestCase):
    def test_reexecution_numeric_transport_requires_exact_decimal_value_and_distinct_bool(self):
        original = {'id': 'sp', 'evidence': [{'bbox': [Decimal('1.0'), Decimal('1.0000000000000000000001')]}]}
        equivalent = {'id': 'sp', 'evidence': [{'bbox': [1, Decimal('1.0000000000000000000001')]}]}
        self.assertTrue(REFRESH.document_equivalence([original], [equivalent])['passed'])
        rounded = {'id': 'sp', 'evidence': [{'bbox': [1, 1.0]}]}
        self.assertFalse(REFRESH.document_equivalence([original], [rounded])['passed'])
        boolean = {'id': 'sp', 'evidence': [{'bbox': [True, Decimal('1.0000000000000000000001')]}]}
        self.assertFalse(REFRESH.document_equivalence([original], [boolean])['passed'])

    def test_reexecution_only_ignores_named_extractor_event_timestamp(self):
        event = {'actor_type': 'automated', 'actor_id': 'curriculos-abertos:page-cell-extractor',
                 'method': 'page-cell-v1.5.0', 'result': 'pending_documentary_review', 'at': 'before'}
        original = {'id': 'sp', 'text': 'literal', 'review_events': [event]}
        fresh = {**original, 'review_events': [{**event, 'at': 'after'}]}
        self.assertTrue(REFRESH.document_equivalence([original], [fresh])['passed'])
        fresh['text'] = 'different'
        self.assertFalse(REFRESH.document_equivalence([original], [fresh])['passed'])
        other = {**original, 'review_events': [{**event, 'actor_id': 'other'}]}
        other_fresh = {**other, 'review_events': [{**other['review_events'][0], 'at': 'after'}]}
        self.assertFalse(REFRESH.document_equivalence([other], [other_fresh])['passed'])

    def test_changed_text_evidence_position_and_numeric_representation_fail(self):
        original = {'id': 'sp', 'text': 'literal', 'evidence': [{'page': 1}],
                    'positions': [{'stage': 'EI'}], 'score': 1}
        for key, value in [('text', 'altered'), ('evidence', [{'page': 2}]),
                           ('positions', [{'stage': 'EF'}]), ('score', 1.0)]:
            with self.subTest(field=key):
                changed = {**original, key: value}
                self.assertFalse(CHECK.mapping_diff({'sp': original}, {'sp': changed})['passed'])

    def test_sample_addition_removal_or_changed_scope_fails(self):
        sample = {'uf': 'SP', 'item_id': 'a', 'stage': 'EI', 'component': 'Campo'}
        original = {'verification': {'samples': [sample]}}
        for values in [[], [sample, sample], [{**sample, 'stage': 'EF'}]]:
            self.assertFalse(CHECK.compare_rows(original,
                {'verification': {'samples': values}}, 'samples')['passed'])

    def test_streamed_shards_bind_sp_relations_and_reject_tampering(self):
        item = {'id': 'sp', 'uf': 'SP', 'source_id': 'sp-curriculo-eief-isbn'}
        relation = {'id': 'r', 'members': [{'item_id': 'sp'}, {'item_id': 'br'}]}
        with tempfile.TemporaryDirectory() as directory, patch.object(CHECK, 'ROOT', Path(directory).resolve()):
            parts = []
            for kind, rows in [('items', [item, {'id': 'br', 'uf': 'BR', 'source_id': 'br-bncc'}]),
                               ('relations', [relation])]:
                raw = b''.join(json.dumps(row).encode() + b'\n' for row in rows)
                path = Path(directory) / (kind + '.jsonl.gz')
                path.write_bytes(gzip.compress(raw))
                parts.append({'path': path.name, 'kind': kind, 'records': len(rows),
                    'bytes': path.stat().st_size, 'sha256': CHECK.sha_file(path),
                    'decoded_bytes': len(raw), 'decoded_sha256': hashlib.sha256(raw).hexdigest()})
            manifest = {'parts': parts, 'item_count': 2, 'relation_count': 1}
            items, relations, _ = CHECK.selected_payloads(manifest)
            self.assertEqual(items, {'sp': item})
            self.assertEqual(relations, {'r': relation})
            parts[0]['decoded_sha256'] = '0' * 64
            with self.assertRaisesRegex(ValueError, 'Decoded shard mismatch'):
                CHECK.selected_payloads(manifest)


if __name__ == '__main__':
    unittest.main()
