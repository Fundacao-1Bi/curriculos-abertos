"""Pure literal decision tests; no PDF, gate, extraction or database access."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_delivery import (_legacy_body_excerpt_results,
                                  _literal_evidence_decision)


class LiteralEvidenceDecision(unittest.TestCase):
    def test_em_whitespace_fold_and_strict_code_token_boundaries(self):
        source_id = 'go-test'
        item = {'code': 'GO-EMCHS304B', 'evidence': [
            {'source_id': source_id, 'page': 479, 'excerpt': 'Investigar\nfenômenos naturais.'},
            {'source_id': source_id, 'page': 479, 'evidence_role': 'code_locator',
             'excerpt': 'GO-EMCHS304B'}]}
        self.assertTrue(_literal_evidence_decision(
            'progressive-em', item, source_id,
            [{'page': 479, 'text': 'GO-EMCHS304B — Investigar fenômenos naturais.'}]))
        # The code's existing regex treats letters and hyphens as token chars.
        for text in ('XGO-EMCHS304B Investigar fenômenos naturais.',
                     'GO-EMCHS304B-X Investigar fenômenos naturais.'):
            with self.subTest(text=text):
                self.assertFalse(_literal_evidence_decision(
                    'progressive-em', item, source_id, [{'page': 479, 'text': text}]))

    def test_em_requires_exact_body_and_matching_source_but_ignores_locator_body(self):
        source_id = 'go-test'
        item = {'code': None, 'evidence': [
            {'source_id': source_id, 'page': 10, 'excerpt': 'Ação e reflexão.'}]}
        pages = [{'page': 10, 'text': 'Contexto: Ação e reflexão. Próximo trecho.'}]
        self.assertTrue(_literal_evidence_decision('progressive-em', item, source_id, pages))
        self.assertFalse(_literal_evidence_decision(
            'progressive-em', item, source_id,
            [{'page': 10, 'text': 'Contexto: Acao e reflexao. Próximo trecho.'}]))

        wrong_source = copy.deepcopy(item)
        wrong_source['evidence'][0]['source_id'] = 'another-source'
        self.assertFalse(_literal_evidence_decision('progressive-em', wrong_source, source_id,
                                                    [{'page': 10, 'text': 'Ação e reflexão.'}]))
        locator_only = {'code': None, 'evidence': [
            {'source_id': source_id, 'page': 10, 'evidence_role': 'code_locator',
             'excerpt': 'Ação e reflexão.'}]}
        self.assertFalse(_literal_evidence_decision('progressive-em', locator_only, source_id,
                                                    [{'page': 10, 'text': 'Ação e reflexão.'}]))

    def test_legacy_profiles_keep_both_ingestion_and_literal_excerpt_guards(self):
        item = {'evidence': [{'source_id': 'sp-EI', 'page': 1, 'excerpt': 'texto'}]}
        pages = [{'page': 1, 'text': 'texto'}]
        self.assertFalse(_literal_evidence_decision(
            'progressive', item, 'sp-EI', pages,
            legacy_evidence_check_passed=False, legacy_body_excerpt_results=[True]))
        self.assertFalse(_literal_evidence_decision(
            'integral', item, 'sp-EI', pages,
            legacy_evidence_check_passed=True, legacy_body_excerpt_results=[False]))
        self.assertTrue(_literal_evidence_decision(
            'integral', item, 'sp-EI', pages,
            legacy_evidence_check_passed=True, legacy_body_excerpt_results=[True]))
        self.assertFalse(_literal_evidence_decision(
            'ready', item, 'sp-EI', pages,
            legacy_evidence_check_passed=True, legacy_body_excerpt_results=[True, False]))

    def test_legacy_excerpt_iteration_short_circuits_false_before_later_exception(self):
        item = {'evidence': [
            {'source_id': 'sp-EI', 'page': 1, 'excerpt': 'first'},
            {'source_id': 'sp-EI', 'page': 2, 'excerpt': 'second'}]}
        pages = [{'page': 1, 'text': 'first'}, {'page': 2, 'text': 'second'}]
        calls = []

        def excerpt_check(evidence, _page_text, _document):
            calls.append(evidence['page'])
            if evidence['page'] == 1:
                return False
            raise RuntimeError('must not evaluate after the first false result')

        # This reproduces the callsite's ordering: evidence_check passed, then
        # all() consumes the lazy excerpt iterable and stops at its first False.
        with patch('progressive_delivery.exact_source_excerpt', side_effect=excerpt_check):
            excerpt_results = _legacy_body_excerpt_results(item, pages, document=None)
            self.assertFalse(_literal_evidence_decision(
                'progressive', item, 'sp-EI', pages,
                legacy_evidence_check_passed=True,
                legacy_body_excerpt_results=excerpt_results))
        self.assertEqual(calls, [1])

    def test_legacy_false_ingestion_result_does_not_consume_excerpt_iterable(self):
        item = {'evidence': [{'source_id': 'sp-EI', 'page': 1, 'excerpt': 'text'}]}
        calls = []

        def excerpt_check(*_args):
            calls.append(True)
            raise RuntimeError('legacy excerpt check must not run after failed ingestion check')

        with patch('progressive_delivery.exact_source_excerpt', side_effect=excerpt_check):
            excerpt_results = _legacy_body_excerpt_results(
                item, [{'page': 1, 'text': 'text'}], document=None)
            self.assertFalse(_literal_evidence_decision(
                'progressive', item, 'sp-EI', [{'page': 1, 'text': 'text'}],
                legacy_evidence_check_passed=False,
                legacy_body_excerpt_results=excerpt_results))
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
