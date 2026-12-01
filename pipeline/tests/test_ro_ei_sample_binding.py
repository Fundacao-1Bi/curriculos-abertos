import importlib.util
import unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parents[2] / 'docs/evidence/'
          'progressive-samples-ro-ei-20261105/bind_ordered_drafts.py')
spec = importlib.util.spec_from_file_location('ro_ei_sample_binding', SCRIPT)
binding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(binding)


class NormalizedTextBindingTests(unittest.TestCase):
    def test_footer_and_heading_require_normalized_recalculation(self):
        cases = [('objetivo', 'mãos. 77', 'mãos.'),
                 ('cabecalho', '5 anos e', '5 anos e\n11 meses)')]
        for item_id, old, new in cases:
            item = {'id': item_id, 'text': old, 'normalized_text': binding.normalize(old)}
            row = binding.normalized_delta(item, {'text': old}, {'text': new})
            self.assertEqual(row['new_normalized_text'], binding.normalize(new))
            self.assertNotEqual(row['old_normalized_text'], row['new_normalized_text'])
            self.assertTrue(row['required_on_real_successor'])
            self.assertEqual(item['text'], old)

    def test_refuses_stale_preimage_or_no_change(self):
        item = {'id': 'x', 'text': 'fonte', 'normalized_text': 'antigo'}
        with self.assertRaises(ValueError):
            binding.normalized_delta(item, {'text': 'fonte'}, {'text': 'corrigido'})
        item['normalized_text'] = binding.normalize(item['text'])
        with self.assertRaises(ValueError):
            binding.normalized_delta(item, {'text': 'outra'}, {'text': 'corrigido'})
        with self.assertRaises(ValueError):
            binding.normalized_delta(item, {'text': 'fonte'}, {'text': 'fonte'})


if __name__ == '__main__':
    unittest.main()
