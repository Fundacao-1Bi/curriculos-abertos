import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('reconcile_p83', Path(__file__).with_name('reconcile-p83-context.py'))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class ContextTest(unittest.TestCase):
    def test_rejects_missing_aggregate_text(self):
        with self.assertRaises(ValueError):
            module.verify_texts('Texto completo do contexto', 'prefixo Texto incompleto do contexto', [('c', 'Texto')])

    def test_rejects_column_not_supported_by_source(self):
        with self.assertRaises(ValueError):
            module.verify_texts('abc def', 'prefix abc def', [('c', 'abc XYZ')])

    def test_invisible_hyphen_and_whitespace_normalization(self):
        module.verify_texts('necessidades e pensar', 'prefixo necessida\u00ad\ndes e pen\u00ad\nsar', [('c', 'necessidades')])

if __name__ == '__main__': unittest.main()
