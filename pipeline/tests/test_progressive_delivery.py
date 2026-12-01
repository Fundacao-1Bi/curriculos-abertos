"""Small isolated beta fixtures; no extraction, database or national candidate."""
import copy
import hashlib
import gzip
import json
import re
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pymupdf
from distribution import read_publication, write_publication
from documentary_roles import LEARNING_KINDS
from progressive_delivery import (context_groups, documentary_role,
                                  evaluate_progressive, inspect_progressive, negative_self_test,
                                  _records_match_verified_shards)

PROJECT = Path(__file__).resolve().parents[2]


class ProgressiveDelivery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'data/schema').mkdir(parents=True)
        shutil.copy(PROJECT / 'data/schema/1.1.0.json', self.root / 'data/schema/1.1.0.json')
        self.sources, self.items, self.samples = [], [], []
        for stage in ('EI', 'EF', 'EM'):
            sid = f'sp-{stage}'
            pdf_path = self.root / f'{sid}.pdf'
            text = 'Identificar elementos e investigar processos naturais.'
            document = pymupdf.open()
            document.new_page().insert_text((30, 50), 'EF01CI01 ' + text)
            document.save(pdf_path)
            document.close()
            source = {'id': sid, 'uf': 'SP', 'title': 'Isolated source', 'issuer': 'SEDUC',
                'official_url': 'https://educacao.sp.gov.br/curriculo', 'artifact_url': None,
                'stages': [stage], 'components': ['Componente'], 'document_type': 'referencial_curricular',
                'normative_parts': ['Core'], 'redistribution': 'original rights', 'status': 'extracted',
                'sha256': hashlib.sha256(pdf_path.read_bytes()).hexdigest(), 'local_path': pdf_path.name}
            item = {'id': f'item-{sid}', 'curriculum_id': sid, 'source_id': sid, 'uf': 'SP',
                'code': 'EF01CI01', 'text': text, 'normalized_text': text.lower(),
                'editorial_note': None, 'kind': 'habilidade', 'parent_id': None,
                'positions': [{'stage': stage, 'component': 'Componente'}],
                'evidence': [{'source_id': sid, 'page': 1, 'section': 'Core', 'excerpt': text}],
                'extraction_revision': 'page-cell-v1.5.0'}
            sample = {'item_id': item['id'], 'source_id': sid, 'uf': 'SP', 'stage': stage,
                'component': 'Componente', 'code': 'EF01CI01', 'page': 1,
                'artifact_sha256': source['sha256'], 'literal_text_in_page': True,
                'text_sha256': hashlib.sha256(text.encode()).hexdigest()}
            self.sources.append(source)
            self.items.append(item)
            self.samples.append(sample)
        self.bundle = {'id': 'isolated-beta', 'schema_version': '1.1.0',
            'extraction_revision': 'page-cell-v1.5.0', 'mapping_revision': 'test',
            'created_at': '2026-11-05T00:00:00Z', 'sources': self.sources,
            'items': self.items, 'relations': [], 'coverage': [],
            'verification': {'samples': self.samples}, 'national_release_ready': False}
        self.inventory = copy.deepcopy(self.sources)
        for source, item in zip(self.inventory, self.items):
            source['progressive_census'] = [{'stage': source['stages'][0], 'component': 'Componente',
                'artifact_sha256': source['sha256'], 'method': 'independent fixture census',
                'reviewer': 'test', 'independent_of_extraction': True,
                'units': [{'label': 'Core', 'page_start': 1, 'page_end': 1, 'stratum': 'Core',
                           'evidence_page': 1, 'excerpt': 'EF01CI01',
                           'expected_learning_count': 1, 'item_ids': [item['id']]}]}]

    def tearDown(self):
        self.temp.cleanup()

    def inspect(self):
        return inspect_progressive(self.bundle, self.inventory, ('SP',),
                                   literal_reviewer=lambda _item, _source: True,
                                   census_evidence_reviewer=lambda _source, _unit: True,
                                   position_reviewer=lambda _item, _source, _sample: True)

    def evaluate(self):
        path = self.root / 'beta.json'
        path.write_text(json.dumps(self.bundle))
        path.with_suffix('.json.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
        # Fixture focuses on other gates; position proofs have separate tests.
        with patch('progressive_delivery.verify_literal_attestation',
                   side_effect=lambda *_args, position_only=False: position_only):
            return evaluate_progressive(self.bundle, path, self.inventory, self.root, ('SP',))

    def test_core_is_available_without_whole_source_receipts(self):
        report = self.evaluate()
        self.assertTrue(report['passed'], report['checks'])
        self.assertEqual(report['profile'], 'progressive')
        self.assertFalse(report['integral_acceptance'])
        self.assertEqual(report['ufs_progressive_ready'], 1)
        self.assertNotIn('ready', report['coverage'][0])
        self.assertNotIn('ready', report['scope_readiness'][0])
        self.assertTrue(any(p['issue'] == 'whole_document_reconciliation_not_required_for_beta' for p in report['pending']))

    def test_literal_sample_cannot_certify_unresolved_word_wrap_even_with_attestation(self):
        text = 'Usar movimen- tos para explorar.'
        item = self.items[0]
        item['text'] = text
        item['evidence'][0]['excerpt'] = text
        self.samples[0]['text_sha256'] = hashlib.sha256(text.encode()).hexdigest()
        self.samples[0]['literal_attestation'] = {'path': 'fixture', 'sha256': 'a' * 64}
        report = inspect_progressive(self.bundle, self.inventory, ('SP',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            literal_attestation_reviewer=lambda *_: True, position_reviewer=lambda *_: True)
        self.assertTrue(any(e.get('item_id') == item['id'] and e.get('issue') == 'sample_text_binding_missing'
                            for e in report['errors']))

    def test_complementary_role_must_match_candidate_before_excluding_source(self):
        source_id = self.sources[0]['id']
        self.inventory[0]['delivery_role'] = 'complementary'
        report = self.inspect()
        self.assertFalse(report['passed'])
        self.assertTrue(any(error.get('source_id') == source_id and
                            error['issue'] == 'source_delivery_role_inventory_mismatch'
                            for error in report['errors']))
        self.assertFalse(any(pending.get('source_id') == source_id and
                             pending['issue'] == 'sample_outside_functional_core'
                             for pending in report['pending']))

        self.inventory[0].pop('delivery_role')
        self.sources[0]['delivery_role'] = 'complementary'
        report = self.inspect()
        self.assertFalse(report['passed'])
        self.assertTrue(any(error.get('source_id') == source_id and
                            error['issue'] == 'source_delivery_role_inventory_mismatch'
                            for error in report['errors']))
        self.assertFalse(any(pending.get('source_id') == source_id and
                             pending['issue'] == 'sample_outside_functional_core'
                             for pending in report['pending']))

    def test_context_and_ornaments_cannot_fill_a_learning_scope(self):
        for kind in ('secao_normativa', 'credito_documental', 'direito_aprendizagem', 'brasao'):
            with self.subTest(kind=kind):
                self.items[0]['kind'] = kind
                self.assertFalse(self.inspect()['passed'])

    def test_each_declared_component_requires_real_content(self):
        self.inventory[0]['components'].append('Componente ausente')
        report = self.inspect()
        self.assertFalse(report['passed'])
        self.assertTrue(any(row['component'] == 'Componente ausente' and not row['progressive_ready']
                            for row in report['scope_readiness']))

    def test_component_display_case_unicode_and_spaces_do_not_hide_learning(self):
        self.inventory[0]['components'] = ['O eu, o outro e o nós']
        self.inventory[0]['progressive_census'][0]['component'] = 'O eu, o outro e o nós'
        self.items[0]['positions'][0]['component'] = 'O EU,  O OUTRO E O NO\u0301S'
        self.samples[0]['component'] = 'O EU,  O OUTRO E O NO\u0301S'
        row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
        self.assertEqual(row['component'], 'O eu, o outro e o nós')
        self.assertEqual(row['item_count'], 1)
        self.assertTrue(row['sampled'])
        self.assertTrue(row['progressive_ready'], row['issues'])
        self.items[0]['positions'].append({'stage': 'EI', 'component': 'O eu, o outro e o nós'})
        row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
        self.assertEqual(row['item_count'], 1)
        self.assertTrue(row['progressive_ready'], row['issues'])

    def test_component_spelling_punctuation_and_accents_are_not_inferred(self):
        for label in ('Componente.', 'Componentes', 'Compónente'):
            with self.subTest(label=label):
                self.items[0]['positions'][0]['component'] = label
                self.samples[0]['component'] = label
                row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
                self.assertEqual(row['item_count'], 0)
                self.assertFalse(row['progressive_ready'])

    def test_distinct_inventory_labels_colliding_by_case_are_not_auto_merged(self):
        self.inventory[0]['components'].append('COMPONENTE')
        rows = [row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI']
        self.assertEqual(len(rows), 2)
        self.assertTrue(all('ambiguous_component_inventory' in row['issues'] for row in rows))
        self.assertTrue(all(not row['progressive_ready'] for row in rows))

    def test_each_mandatory_source_in_a_shared_scope_needs_learning_and_sample(self):
        extra = copy.deepcopy(self.sources[0])
        extra['id'] = 'sp-ei-second-source'
        self.sources.append(extra)
        extra_inventory = copy.deepcopy(extra)
        extra_inventory['progressive_census'] = [{'stage': 'EI', 'component': 'Componente',
            'artifact_sha256': extra['sha256'], 'method': 'fixture census', 'reviewer': 'test',
            'independent_of_extraction': True, 'units': [{'label': 'Core', 'page_start': 1,
                'page_end': 1, 'stratum': 'Core', 'evidence_page': 1, 'excerpt': 'EF01CI01',
                'expected_learning_count': 1, 'item_ids': ['second-source-item']}]}]
        self.inventory.append(extra_inventory)
        row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
        self.assertFalse(row['progressive_ready'])
        self.assertEqual(row['missing_learning_source_ids'], [extra['id']])
        self.assertEqual(row['missing_sample_source_ids'], [extra['id']])

        item = copy.deepcopy(self.items[0])
        item.update(id='second-source-item', source_id=extra['id'])
        item['evidence'][0]['source_id'] = extra['id']
        self.items.append(item)
        row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
        self.assertEqual(row['missing_learning_source_ids'], [])
        self.assertEqual(row['missing_sample_source_ids'], [extra['id']])
        self.assertFalse(row['progressive_ready'])

        sample = copy.deepcopy(self.samples[0])
        sample.update(item_id=item['id'], source_id=extra['id'])
        self.samples.append(sample)
        row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
        self.assertEqual(row['missing_sample_source_ids'], [])
        self.assertTrue(row['progressive_ready'])

    def test_missing_independent_census_blocks_covered_scope(self):
        self.inventory[0].pop('progressive_census')
        row = next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')
        self.assertFalse(row['progressive_ready'])
        self.assertEqual(row['census_issues']['sp-EI'], ['independent_census_missing'])

    def test_census_excerpt_must_match_pinned_pdf(self):
        self.inventory[0]['progressive_census'][0]['units'][0]['excerpt'] = 'Not present on page'
        report = self.evaluate()
        self.assertFalse(report['passed'])
        row = next(row for row in report['scope_readiness'] if row['stage'] == 'EI')
        self.assertIn('independent_census_primary_evidence_unverified', row['census_issues']['sp-EI'])

    def test_another_uf_cannot_mask_a_missing_scope(self):
        self.items[0]['uf'] = 'RJ'
        self.assertFalse(self.inspect()['passed'])
        self.assertTrue(negative_self_test()['passed'])

    def test_changed_code_or_page_invalidates_anchored_sample(self):
        for field, value in [('code', 'OTHER'), ('page', 2), ('artifact_sha256', '0' * 64)]:
            with self.subTest(field=field):
                original = self.samples[0][field]
                self.samples[0][field] = value
                self.assertFalse(self.inspect()['passed'])
                self.samples[0][field] = original

    def test_changed_text_with_same_id_code_page_rejects_old_sample(self):
        self.items[0]['text'] = 'Different wording with unchanged identity.'
        report = self.inspect()
        self.assertFalse(report['passed'])
        self.assertTrue(any(error['issue'] == 'sample_text_hash_mismatch' for error in report['errors']))

    def test_rehashed_false_literal_claim_is_rechecked_against_pinned_pdf(self):
        # The original evidence and ID remain unchanged while an incorrect
        # sample claim is rebound to a newly forged hash of the item text.
        self.items[0]['text'] = 'Texto fabricado que nao aparece no documento original.'
        self.items[0]['normalized_text'] = self.items[0]['text'].lower()
        self.samples[0]['text_sha256'] = hashlib.sha256(self.items[0]['text'].encode()).hexdigest()
        report = self.evaluate()
        self.assertFalse(report['passed'])
        self.assertTrue(any(error['item_id'] == self.items[0]['id'] and
                            error['issue'] == 'sample_text_binding_missing'
                            for error in report['errors']))

    def test_relabelled_component_needs_documentary_position_proof(self):
        # Matching item, sample, inventory and census cannot establish that a
        # component heading in the original document governs this item.
        fake = 'Matemática'
        self.sources[1]['components'] = [fake]
        self.inventory[1]['components'] = [fake]
        self.inventory[1]['progressive_census'][0]['component'] = fake
        self.items[1]['positions'][0]['component'] = fake
        self.samples[1]['component'] = fake
        path = self.root / 'position.json'
        path.write_text(json.dumps(self.bundle))
        path.with_suffix('.json.sha256').write_text(hashlib.sha256(path.read_bytes()).hexdigest())
        report = evaluate_progressive(self.bundle, path, self.inventory, self.root, ('SP',))
        self.assertFalse(report['passed'])
        self.assertTrue(any(error.get('item_id') == self.items[1]['id'] and
                            error['issue'] == 'sample_position_unverified'
                            for error in report['errors']))

    def test_hashed_literal_sample_without_primary_reviewer_fails_closed(self):
        report = inspect_progressive(self.bundle, self.inventory, required_ufs=('SP',),
                                     census_evidence_reviewer=lambda _source, _unit: True,
                                     position_reviewer=lambda *_: True)
        self.assertTrue(any(error['issue'] == 'sample_text_binding_missing'
                            for error in report['errors']))

    def test_nonliteral_sample_needs_explicit_typographic_verifier(self):
        self.samples[0]['literal_text_in_page'] = False
        report = self.inspect()
        self.assertTrue(any(error['issue'] == 'sample_literal_failure' for error in report['errors']))
        # The gate must call the dedicated verifier; it may not accept a generic
        # false literal flag merely because a text hash is present.
        self.samples[0]['typographic_equivalence'] = {'fixture': True}
        report = inspect_progressive(self.bundle, self.inventory, required_ufs=('SP',),
            typographic_sample_reviewer=lambda item, source, sample: False,
            position_reviewer=lambda *_: True)
        self.assertTrue(any(error['issue'] == 'sample_literal_failure' for error in report['errors']))
        report = inspect_progressive(self.bundle, self.inventory, required_ufs=('SP',),
            census_evidence_reviewer=lambda source, unit: True,
            typographic_sample_reviewer=lambda item, source, sample: True,
            position_reviewer=lambda *_: True)
        self.assertFalse(any(error['issue'] == 'sample_literal_failure' for error in report['errors']))
        self.assertTrue(any(entry['method'] == 'reviewed-typographic-span-equivalence'
                            for entry in report['sample_revalidations']))

    def test_legacy_samples_recheck_current_pdf_without_reextracting(self):
        for sample in self.samples:
            sample.pop('text_sha256')
        self.assertFalse(inspect_progressive(self.bundle, self.inventory, ('SP',),
                         census_evidence_reviewer=lambda _source, _unit: True)['passed'])
        report = self.evaluate()
        self.assertTrue(report['passed'], report['checks'])
        self.assertEqual(len(report['sample_revalidations']), 3)
        self.items[0]['text'] = 'Incorrect replacement wording.'
        self.items[0]['evidence'][0]['excerpt'] = self.items[0]['text']
        self.assertFalse(self.evaluate()['passed'])

    def test_sample_page_requires_a_nonempty_documentary_fragment(self):
        # Page 1 contains the full text; an empty fragment on page 2 must not
        # turn page 2 into a valid anchor, even for a legacy PDF recheck.
        source = self.sources[0]
        pdf_path = self.root / source['local_path']
        document = pymupdf.open(pdf_path)
        document.new_page().insert_text((30, 50), 'Unrelated page')
        replacement = self.root / 'replacement.pdf'
        document.save(replacement)
        document.close()
        replacement.replace(pdf_path)
        sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        source['sha256'] = sha
        self.inventory[0]['sha256'] = sha
        self.inventory[0]['progressive_census'][0]['artifact_sha256'] = sha
        self.items[0]['evidence'].append({'source_id': source['id'], 'page': 2, 'excerpt': ''})
        self.samples[0].update(page=2, artifact_sha256=sha)
        for excerpt, role in [('', None), ('   ', None), ('Unrelated page', 'code_locator')]:
            self.items[0]['evidence'][1].update(excerpt=excerpt, evidence_role=role)
            for hashed in (True, False):
                with self.subTest(excerpt=excerpt, text_hash_present=hashed):
                    if hashed:
                        self.samples[0]['text_sha256'] = hashlib.sha256(self.items[0]['text'].encode()).hexdigest()
                    else:
                        self.samples[0].pop('text_sha256', None)
                    report = self.evaluate()
                    self.assertFalse(report['passed'])
                    self.assertTrue(any(e['issue'] == 'sample_anchor_mismatch' for e in report['errors']))

    def test_sampled_ocr_needs_verified_provenance_even_with_text_hash(self):
        self.items[0]['evidence'][0]['ocr_reference_path'] = 'untrusted.json'
        report = self.evaluate()
        self.assertFalse(report['passed'])
        self.assertTrue(any(e['issue'] == 'sample_ocr_provenance_or_geometry_unverified' for e in report['errors']))
        with patch('progressive_delivery.verify_derived_ocr', return_value=True) as verifier, \
                patch('ingest.evidence_check', return_value=True):
            self.assertTrue(self.evaluate()['passed'])
            verifier.assert_called_once()
        del self.items[0]['evidence'][0]['ocr_reference_path']
        self.items[0]['evidence'][0]['method'] = 'existing-ocr-derived'
        report = self.evaluate()
        self.assertTrue(any(e['issue'] == 'sample_ocr_provenance_or_geometry_unverified' for e in report['errors']))

    def test_legacy_sample_without_pdf_or_text_hash_fails_closed(self):
        self.samples[0].pop('text_sha256')
        (self.root / self.sources[0]['local_path']).unlink()
        self.assertFalse(self.evaluate()['passed'])

    def test_critical_errors_and_schema_failures_still_block_beta(self):
        self.bundle['coverage'] = [{'uf': 'SP', 'stage': 'EI', 'component': 'Componente',
                                    'critical_errors': ['code/text mismatch']}]
        self.assertFalse(self.evaluate()['passed'])
        self.bundle['coverage'] = []
        self.inventory[0]['critical_errors'] = ['source currently invalid']
        self.assertFalse(self.evaluate()['passed'])
        report = self.inspect()
        affected = next(row for row in report['scope_readiness'] if row['stage'] == 'EI')
        unaffected = next(row for row in report['scope_readiness'] if row['stage'] == 'EF')
        self.assertFalse(affected['progressive_ready'])
        self.assertIn('source_critical_errors', affected['issues'])
        self.assertEqual(affected['critical_source_ids'], ['sp-EI'])
        self.assertTrue(unaffected['progressive_ready'])
        self.assertFalse(report['coverage'][0]['progressive_ready'])
        self.inventory[0].pop('critical_errors')
        self.assertTrue(self.inspect()['passed'])
        self.sources[0]['critical_errors'] = ['issue in bundle source']
        self.assertFalse(next(row for row in self.inspect()['scope_readiness'] if row['stage'] == 'EI')['progressive_ready'])
        self.sources[0].pop('critical_errors')
        self.items[0]['positions'][0]['years'] = [99]
        self.assertFalse(self.evaluate()['passed'])

    def test_undeclared_multi_stage_components_do_not_become_an_integrated_scope(self):
        self.inventory[0].update(stages=['EI', 'EF'], components=[])
        self.sources[0].update(stages=['EI', 'EF'], components=[])
        report = self.inspect()
        self.assertFalse(report['passed'])
        self.assertTrue(any('curricular_scope_inventory_missing' in row['issues']
                            for row in report['scope_readiness']))

    def test_only_reviewed_essential_dependency_requires_document_availability(self):
        owner = copy.deepcopy(self.sources[0])
        owner.update(id='normative-act', document_type='ato_normativo')
        self.sources.append(owner)
        inventory_owner = copy.deepcopy(owner)
        dependency = {'title': 'Separate curricular document', 'related_source_id': 'supplement',
            'artifact_sha256': owner['sha256'], 'mandatory': True,
            'evidence': [{'source_id': owner['id'], 'page': 1, 'excerpt': 'EF01CI01'}]}
        inventory_owner['expected_related_documents'] = [dependency]
        self.inventory.append(inventory_owner)
        report = self.evaluate()
        self.assertFalse(report['passed'])
        self.assertTrue(any(e['issue'] == 'dependency_core_review_missing' for e in report['errors']))
        review = {'essential': False, 'actor_id': 'reviewer', 'method': 'documentary review',
                  'rationale': 'It is outside the learning nucleus'}
        dependency['progressive_core_review'] = review
        self.assertTrue(self.evaluate()['passed'])
        dependency['evidence'][0]['excerpt'] = 'not in the primary document'
        report = self.evaluate()
        self.assertTrue(any(e['issue'] == 'dependency_review_evidence_unverified' for e in report['errors']))
        dependency['evidence'][0]['excerpt'] = 'EF01CI01'
        review.update(essential=True, affected_scopes=[{'stage': 'EI', 'component': 'Componente'}])
        report = self.evaluate()
        self.assertFalse(report['passed'])
        self.assertTrue(any(e['issue'] == 'essential_dependency_unavailable_or_unbound' for e in report['errors']))
        self.assertFalse(next(row for row in report['scope_readiness'] if row['stage'] == 'EI')['progressive_ready'])
        self.assertTrue(next(row for row in report['scope_readiness'] if row['stage'] == 'EF')['progressive_ready'])
        supplement = copy.deepcopy(owner)
        supplement.update(id='supplement', document_type='complemento_curricular')
        self.sources.append(supplement)
        self.inventory.append(copy.deepcopy(supplement))
        self.assertTrue(self.evaluate()['passed'])
        dependency['artifact_sha256'] = '0' * 64
        self.assertFalse(self.evaluate()['passed'])
        dependency['artifact_sha256'] = owner['sha256']
        review['affected_scopes'][0]['component'] = 'Invented scope'
        self.assertFalse(self.evaluate()['passed'])
        review['affected_scopes'][0]['component'] = 'Componente'
        dependency['evidence'][0]['excerpt'] = 'not in the primary document'
        report = self.evaluate()
        self.assertTrue(any(e['issue'] == 'essential_dependency_evidence_unverified' for e in report['errors']))

    def test_complementary_document_is_deferred_not_a_core_obligation(self):
        complement = {**self.inventory[0], 'id': 'optional-electives',
                      'document_type': 'complemento_curricular', 'components': ['Eletivas']}
        self.inventory.append(complement)
        self.assertTrue(self.evaluate()['passed'])

    def test_complementary_literal_sample_is_reported_without_blocking_core(self):
        complement = {**self.sources[0], 'id': 'electives', 'document_type': 'complemento_curricular'}
        self.sources.append(complement)
        self.inventory.append(copy.deepcopy(complement))
        self.bundle['items'].append({**self.items[0], 'id': 'elective-item', 'source_id': 'electives',
                                   'evidence': [{'source_id': 'electives', 'page': 1, 'excerpt': self.items[0]['text']}]})
        self.samples.append({**self.samples[0], 'item_id': 'elective-item', 'source_id': 'electives',
                             'literal_text_in_page': False})
        report = self.evaluate()
        self.assertTrue(report['passed'], report['checks'])
        self.assertTrue(any(row['issue'] == 'sample_outside_functional_core' for row in report['pending']))

    def test_rejected_withdrawn_or_failed_items_cannot_fill_the_core(self):
        for field, value in [('publication_status', 'rejected'), ('publication_status', 'withdrawn'),
                             ('technical_validation_status', 'invalid'), ('technical_validation_status', 'failed')]:
            with self.subTest(field=field, value=value):
                self.items[0][field] = value
                self.assertFalse(self.inspect()['passed'])
                self.items[0].pop(field)

    def test_context_can_remain_in_located_blocks(self):
        context = {**self.items[0], 'id': 'context-a', 'kind': 'secao_normativa'}
        other = {**context, 'id': 'context-b'}
        self.assertEqual(documentary_role(context), 'context')
        self.assertEqual(len(context_groups([context, other])), 1)
        self.bundle['items'] += [context, other]
        self.assertTrue(self.evaluate()['passed'])

    def test_pinned_shards_cannot_certify_modified_in_memory_items(self):
        metadata = {key: value for key, value in self.bundle.items() if key not in ('id', 'items', 'relations')}
        metadata.update(schema_path='data/schema/1.1.0.json',
                        schema_sha256=hashlib.sha256((self.root / 'data/schema/1.1.0.json').read_bytes()).hexdigest())
        manifest, path, _, _ = write_publication(self.root, metadata, self.items, [], advertise=False)
        read = read_publication(self.root, path)
        with patch('progressive_delivery.verify_literal_attestation',
                   side_effect=lambda *_args, position_only=False: position_only):
            self.assertTrue(evaluate_progressive(read, path, self.inventory, self.root, ('SP',))['passed'])
            read['items'][0]['text'] = 'Mutated after shard verification'
            report = evaluate_progressive(read, path, self.inventory, self.root, ('SP',))
        self.assertFalse(report['passed'])
        self.assertIn('pinned sharded artifact', str(report['checks'][0]))

    def test_shard_binding_compares_objects_without_reencoding_producer_key_order(self):
        path = self.root / 'small.jsonl.gz'
        # JavaScript serializes integer-like object keys numerically, unlike
        # Python's lexicographic sort_keys, while both decode to the same object.
        with gzip.open(path, 'wb') as stream:
            stream.write(b'{"cells":{"2":"two","10":"ten"},"id":"a"}\n')
            stream.write(b'{"id":"b"}\n')
        stored = {'parts': [{'kind': 'items', 'path': path.name}]}
        items = [{'id': 'a', 'cells': {'2': 'two', '10': 'ten'}}, {'id': 'b'}]
        self.assertTrue(_records_match_verified_shards(self.root, stored, {'items': items, 'relations': []}))
        for changed in ([{**items[0], 'id': 'changed'}, items[1]], list(reversed(items)), items[:1], items + [items[1]]):
            self.assertFalse(_records_match_verified_shards(self.root, stored, {'items': changed, 'relations': []}))

    def test_learning_taxonomy_stays_equal_to_public_contract(self):
        ts = (PROJECT / 'src/domain/item-kinds.ts').read_text()
        learning = re.search(r'learning:\s*\[(.*?)\]', ts, re.S).group(1)
        self.assertEqual(LEARNING_KINDS, frozenset(re.findall(r"'([^']+)'", learning)))


if __name__ == '__main__':
    unittest.main()
