import unittest

from pipeline.progressive_literal_text import exact_excerpt_on_page, exact_sample_fragments, exact_source_excerpt


class LiteralTextTests(unittest.TestCase):
    def test_preserves_accents_punctuation_and_spelling(self):
        item = {'text': 'Explorar ações e sons.', 'evidence': [{'excerpt': 'Explorar ações\ne sons.'}]}
        self.assertTrue(exact_sample_fragments(item))
        self.assertTrue(exact_excerpt_on_page('Explorar ações e sons.', 'Explorar ações\ne sons.'))
        self.assertFalse(exact_excerpt_on_page('ação', 'reação'))
        self.assertFalse(exact_excerpt_on_page('ação', 'ações'))
        self.assertTrue(exact_excerpt_on_page('ação', '(ação),'))
        for changed in ('Explorar acoes e sons.', 'Explorar ações e sons', 'Explorar AÇÕES e sons.'):
            self.assertFalse(exact_excerpt_on_page(item['text'], changed))
            self.assertFalse(exact_sample_fragments(dict(item, text=changed)))

    def test_ambiguous_word_wrap_fails_even_when_fragment_and_text_match(self):
        for text in ('Usar movimen- tos.', 'Usar movimen-\ntos.', 'Usar movimen\u00ad tos.',
                     'Usar movimen\u00adtos.', 'Usar movimen-\u200btos.', 'Usar movimen-\ufefftos.'):
            item = {'text': text, 'evidence': [{'excerpt': text}]}
            self.assertFalse(exact_sample_fragments(item))
            self.assertFalse(exact_excerpt_on_page(text, text))
        self.assertFalse(exact_excerpt_on_page('Usar movimentos.', 'Usar movimen-\ntos.'))

    def test_exact_native_box_recovers_multicolumn_without_fuzzy_matching(self):
        import pymupdf
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((40, 60), 'Explorar os sons.')
        evidence = {'page': 1, 'bbox': [35, 45, 180, 65], 'excerpt': 'Explorar os sons.'}
        self.assertTrue(exact_source_excerpt(evidence, 'outro texto', pdf))
        for change in ({'excerpt': 'Explorar os son.'}, {'bbox': [-1, 0, 30, 30]},
                       {'bbox': [False, 0, 30, 30]}, {'bbox': [0, 0, 99999, 99999]},
                       {'bbox': [200, 200, 300, 300]}, {'bbox': None}, {'page': 2}):
            self.assertFalse(exact_source_excerpt(dict(evidence, **change), 'Explorar os sons.', pdf))
        self.assertTrue(exact_source_excerpt({'page': 1, 'excerpt': 'Explorar os sons.'}, 'Explorar os sons.', pdf))
        pdf.close()


if __name__ == '__main__':
    unittest.main()
