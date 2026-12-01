"""Scope routing for the exact, reviewed RR labels; fixtures never publish data."""
import copy
import hashlib
import json
import unittest
from pathlib import Path

from progressive_delivery import inspect_progressive
from rr_ei_scope_alias import compile_alias_reviewer, SOURCE, PDF_SHA

ROOT = Path(__file__).resolve().parents[2]
PROOF = ROOT / 'docs/evidence/source-audit-rr/progressive-20261105'


class RrAliasRouting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.review = (PROOF / 'rr-alias-eca-independent-review-20261105.json').read_bytes()
        cls.draft = (PROOF / 'ei-census-and-samples-draft-v4.json').read_bytes()
        cls.manifest = (ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json').read_bytes()
        cls.reviewer = staticmethod(compile_alias_reviewer(cls.manifest, cls.review, cls.draft))

    def setUp(self):
        row = json.loads(self.review)['mappings'][0]
        self.component, self.label = row['proposed_component'], row['source_label']
        ident, page = row['item_ids'][0], row['header_pages'][0]
        self.source = {'id': SOURCE, 'uf': 'RR', 'sha256': PDF_SHA, 'stages': ['EI'],
            'stage_component_inventory': {'EI': [self.component]}, 'components': []}
        self.item = {'id': ident, 'source_id': SOURCE, 'uf': 'RR', 'kind': 'objetivo_aprendizagem',
            'code': 'EI01CG01', 'text': 'Texto verificado.',
            'positions': [{'stage': 'EI', 'component': self.label, 'field': self.label,
                'position_evidence': {'field': {'source_id': SOURCE, 'page': page}}}],
            'evidence': [{'source_id': SOURCE, 'page': page, 'excerpt': 'Texto verificado.'}]}
        self.sample = {'item_id': ident, 'source_id': SOURCE, 'uf': 'RR', 'stage': 'EI',
            'component': self.label, 'code': self.item['code'], 'page': page,
            'artifact_sha256': PDF_SHA, 'literal_text_in_page': True,
            'text_sha256': hashlib.sha256(self.item['text'].encode()).hexdigest()}
        self.source['progressive_census'] = [{'stage': 'EI', 'component': self.component,
            'artifact_sha256': PDF_SHA, 'method': 'fixture', 'reviewer': 'fixture',
            'independent_of_extraction': True, 'units': [{'label': 'fixture', 'page_start': page,
                'page_end': page, 'evidence_page': page, 'excerpt': 'fixture', 'stratum': 'one',
                'expected_learning_count': 1, 'item_ids': [ident]}]}]

    def inspect(self, alias=True):
        result = inspect_progressive({'sources': [self.source], 'items': [self.item],
            'verification': {'samples': [self.sample]}}, [self.source], ('RR',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: True,
            scoped_alias_reviewer=self.reviewer if alias else None)
        return next(row for row in result['scope_readiness'] if row['stage'] == 'EI')

    def test_scopes_samples_and_census_use_the_same_reviewed_assignment(self):
        before = copy.deepcopy((self.source, self.item, self.sample))
        self.assertFalse(self.inspect(False)['progressive_ready'])
        self.assertTrue(self.inspect()['progressive_ready'])
        self.assertEqual((self.source, self.item, self.sample), before)

    def test_wrong_item_heading_and_sample_do_not_gain_a_scope(self):
        for mutation in ('id', 'heading', 'label', 'sample_scope'):
            with self.subTest(mutation=mutation):
                saved = copy.deepcopy((self.item, self.sample))
                if mutation == 'id': self.item['id'] += '-other'; self.sample['item_id'] = self.item['id']
                if mutation == 'heading': self.item['positions'][0]['position_evidence']['field']['page'] += 1
                if mutation == 'label': self.item['positions'][0]['component'] += 'x'
                if mutation == 'sample_scope': self.sample['component'] = self.component
                self.assertFalse(self.inspect()['progressive_ready'])
                self.item, self.sample = saved

    def test_unreviewed_bytes_cannot_compile(self):
        for manifest, review, draft in ((self.manifest+b' ', self.review, self.draft),
                                       (self.manifest, self.review+b' ', self.draft),
                                       (self.manifest, self.review, self.draft+b' ')):
            with self.assertRaises(ValueError): compile_alias_reviewer(manifest, review, draft)

