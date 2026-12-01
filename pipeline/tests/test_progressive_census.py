"""The census is independent input, never inferred from the extraction."""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_census import validate_scope_census


class ProgressiveCensusTest(unittest.TestCase):
    def setUp(self):
        self.source = {'id': 's', 'sha256': 'a' * 64, 'progressive_census': [{
            'stage': 'EF', 'component': 'Ciências', 'artifact_sha256': 'a' * 64,
            'method': 'Independent table count', 'reviewer': 'automated reviewer',
            'independent_of_extraction': True, 'units': [
                {'label': '1º ano', 'page_start': 10, 'page_end': 12,
                 'stratum': 'anos iniciais', 'excerpt': 'Tabela primeiro ano', 'evidence_page': 10,
                 'expected_learning_count': 2, 'item_ids': ['a', 'b']},
                {'label': '2º ano', 'page_start': 13, 'page_end': 14,
                 'stratum': 'anos finais', 'excerpt': 'Tabela segundo ano', 'evidence_page': 13,
                 'expected_learning_count': 1, 'item_ids': ['c']},
            ]}]}
        self.items = [{'id': item_id, 'evidence': [{'source_id': 's', 'page': page}]}
                      for item_id, page in [('a', 10), ('b', 12), ('c', 13)]]

    def check(self, sampled=('a', 'c')):
        return validate_scope_census(self.source, 'EF', 'Ciências', self.items, sampled,
                                     lambda source, unit: True)

    def test_independent_units_and_stratified_samples(self):
        self.assertEqual(self.check(), [])
        self.assertIn('independent_census_stratum_sample_missing', self.check(('a',)))
        self.source['progressive_census'][0]['units'][1]['stratum'] = 'anos iniciais'
        self.assertEqual(self.check(('a',)), [])

    def test_primary_evidence_must_be_reviewed(self):
        result = validate_scope_census(self.source, 'EF', 'Ciências', self.items, {'a', 'c'})
        self.assertIn('independent_census_primary_evidence_unverified', result)
        result = validate_scope_census(self.source, 'EF', 'Ciências', self.items, {'a', 'c'},
                                       lambda source, unit: False)
        self.assertIn('independent_census_primary_evidence_unverified', result)

    def test_a_single_extracted_example_cannot_prove_an_omitted_table(self):
        self.items.pop()
        self.assertIn('independent_census_item_set_mismatch', self.check())

    def test_missing_census_and_wrong_source_hash_fail_closed(self):
        census = self.source.pop('progressive_census')
        self.assertIn('independent_census_missing', self.check())
        self.source['progressive_census'] = census
        census[0]['artifact_sha256'] = 'b' * 64
        self.assertIn('independent_census_provenance_invalid', self.check())

    def test_count_duplicates_and_wrong_page_are_rejected(self):
        self.source['progressive_census'][0]['units'][0]['item_ids'] = ['a', 'a']
        self.assertIn('independent_census_item_set_mismatch', self.check())
        self.source['progressive_census'][0]['units'][0]['item_ids'] = ['a', 'b']
        self.items[1]['evidence'][0]['page'] = 20
        self.assertIn('independent_census_item_locator_mismatch', self.check())
        self.source['progressive_census'][0]['units'][0]['expected_learning_count'] = 3
        self.assertIn('independent_census_unit_invalid', self.check())

    def test_ambiguous_and_non_independent_censuses_are_rejected(self):
        self.source['progressive_census'].append(copy.deepcopy(self.source['progressive_census'][0]))
        self.assertIn('independent_census_missing_or_ambiguous', self.check())
        self.source['progressive_census'].pop()
        self.source['progressive_census'][0]['independent_of_extraction'] = False
        self.assertIn('independent_census_provenance_invalid', self.check())


if __name__ == '__main__':
    unittest.main()
