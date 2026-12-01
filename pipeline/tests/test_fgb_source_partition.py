"""Versioned FGB source/component partition over the cumulative publication."""
import copy
import json
import unittest
from unittest.mock import patch

import pipeline.tests.test_progressive_delivery as fixtures
from progressive_delivery import UFS, core_scopes, evaluate_progressive, inspect_progressive
from progressive_em_scope import canonical, digest, inspect_delivery_scope


class FGBSourcePartition(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.ProgressiveDelivery()
        self.f.setUp()
        self.source = copy.deepcopy(self.f.sources[2])
        self.source.update(id='sp-em-outside')
        self.f.sources.append(self.source)
        self.f.inventory.append(copy.deepcopy(self.source))
        self.envelope = core_scopes(self.f.inventory, ('SP',), ('EM',))
        self.review = {
            'schema': 'curriculos/em-delivery-scope/2', 'profile': 'progressive-em',
            'curriculum_part': 'formacao_geral_basica', 'publication': self.f.bundle['id'],
            'bundle_sha256': 'b' * 64, 'inventory_sha256': digest(canonical(self.f.inventory)),
            'required_ufs': ['SP'], 'reviewer': 'independent-fixture-reviewer',
            'method': 'independent-documentary-boundary-review', 'reviewed_at': '2026-11-16',
            'independent_of_extraction': True,
            'sources': [self.entry(self.f.sources[2], 'mixed'), self.entry(self.source, 'outside_fgb')]}

    def tearDown(self):
        self.f.tearDown()

    @staticmethod
    def entry(source, part):
        return {'source_id': source['id'], 'artifact_sha256': source['sha256'],
                'scopes': [{'component': 'Componente', 'part': part,
                            'rationale': 'Independent original documentary boundary.',
                            'evidence': [{'source_id': source['id'], 'page': 1, 'excerpt': 'EF01CI01'}]}]}

    def scope(self, review=None, verifier=lambda *_: True):
        raw = canonical(self.review if review is None else review)
        path = self.f.root / 'scope.json'
        path.write_bytes(raw)
        return inspect_delivery_scope(self.f.root, path, digest(raw), self.f.inventory,
                                      self.f.bundle, 'b' * 64, self.envelope, ('SP',), verifier)

    def inspect(self, partition):
        return inspect_progressive(self.f.bundle, self.f.inventory, ('SP',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: True, required_stages=('EM',),
            source_scope_exclusions=partition['deferred_source_scopes'])

    def test_v2_excludes_only_verified_declaration_and_keeps_corpus(self):
        before = copy.deepcopy(self.f.bundle)
        scope = self.scope()
        self.assertEqual(scope['status'], 'reviewed')
        self.assertTrue(scope['source_partition_validated'])
        self.assertEqual(scope['reviewed_ufs'], ['SP'])
        self.assertEqual(scope['deferred_source_scopes'], [{'uf': 'SP', 'stage': 'EM',
            'component': 'Componente', 'source_id': 'sp-em-outside'}])
        report = self.inspect(scope)
        self.assertTrue(report['passed'], report['errors'])
        self.assertEqual(report['scope_readiness'][0]['source_ids'], ['sp-EM'])
        self.assertEqual(report['em_envelope_source_declarations'], 2)
        self.assertEqual(report['fgb_required_source_declarations'], 1)
        self.assertEqual(self.f.bundle, before)
        self.assertFalse(inspect_progressive(self.f.bundle, self.f.inventory, ('SP',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: True, required_stages=('EM',))['passed'])

    def test_v1_retains_preexisting_full_em_envelope(self):
        self.review['schema'] = 'curriculos/em-delivery-scope/1'
        scope = self.scope()
        self.assertEqual(scope['status'], 'reviewed')
        self.assertFalse(scope['exclusions_applied'])
        self.assertEqual(scope['deferred_source_scopes'], [])
        self.assertFalse(self.inspect(scope)['passed'])

    def test_partial_v2_retains_missing_source_and_blocks_national_boundary(self):
        extra = copy.deepcopy(self.source)
        extra.update(id='sp-em-unreviewed')
        self.f.sources.append(extra)
        self.f.inventory.append(copy.deepcopy(extra))
        self.envelope = core_scopes(self.f.inventory, ('SP',), ('EM',))
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        scope = self.scope()
        self.assertEqual(scope['status'], 'pending')
        self.assertEqual(scope['missing_source_ids'], ['sp-em-unreviewed'])
        self.assertEqual(scope['reviewed_ufs'], [])
        report = self.inspect(scope)
        self.assertFalse(report['passed'])
        self.assertEqual(report['scope_readiness'][0]['source_ids'], ['sp-EM', 'sp-em-unreviewed'])

    def test_invalid_anchor_or_inventory_aborts_all_exclusions(self):
        bad = self.scope(verifier=lambda source, _: source['id'] != 'sp-EM')
        self.assertEqual(bad['status'], 'invalid')
        self.assertEqual(bad['deferred_source_scopes'], [])
        self.assertFalse(bad['source_partition_validated'])
        self.review['inventory_sha256'] = '0' * 64
        self.assertEqual(self.scope()['deferred_source_scopes'], [])

    def test_mixed_and_fgb_are_never_excluded(self):
        for part in ('mixed', 'fgb'):
            with self.subTest(part=part):
                self.review['sources'][1]['scopes'][0]['part'] = part
                scope = self.scope()
                self.assertEqual(scope['deferred_source_scopes'], [])
                self.assertFalse(self.inspect(scope)['passed'])

    def test_outside_only_uf_stays_explicitly_missing_fgb(self):
        self.review['sources'][0]['scopes'][0]['part'] = 'outside_fgb'
        scope = self.scope()
        self.assertEqual(scope['status'], 'pending')
        self.assertEqual(scope['reviewed_ufs'], [])
        report = self.inspect(scope)
        self.assertEqual(report['required_scopes'], 1)
        self.assertFalse(report['coverage'][0]['progressive_ready'])

    def test_outside_source_structural_defect_and_dependency_remain_blocking(self):
        item = copy.deepcopy(self.f.items[2])
        item.update(id='outside-invalid', source_id='sp-em-outside', synthetic=True)
        item['evidence'][0]['source_id'] = item['source_id']
        self.f.items.append(item)
        self.assertFalse(self.inspect(self.scope())['passed'])
        self.f.items.pop()
        self.f.inventory[-1]['expected_related_documents'] = [{'related_source_id': 'missing',
            'artifact_sha256': 'a' * 64, 'evidence': [{'source_id': self.source['id'], 'page': 1,
                                                     'excerpt': 'EF01CI01'}],
            'progressive_core_review': {'essential': True, 'actor_id': 'test', 'method': 'test',
                'rationale': 'May affect core EM',
                'affected_scopes': [{'stage': 'EM', 'component': 'Componente'}]}}]
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.assertIn('essential_dependency_unavailable_or_unbound', str(self.inspect(self.scope())['errors']))

    def evaluate(self, required_ufs=('SP',)):
        path = self.f.root / 'beta.json'
        raw = json.dumps(self.f.bundle).encode()
        path.write_bytes(raw)
        path.with_suffix('.json.sha256').write_text(digest(raw))
        self.review['bundle_sha256'] = digest(raw)
        scope_path = self.f.root / 'v2.json'
        scope_raw = canonical(self.review)
        scope_path.write_bytes(scope_raw)
        with patch('progressive_delivery.verify_literal_attestation',
                   side_effect=lambda *_args, position_only=False: position_only):
            return evaluate_progressive(self.f.bundle, path, self.f.inventory, self.f.root, required_ufs,
                profile='progressive-em', delivery_scope_path=scope_path, delivery_scope_sha256=digest(scope_raw))

    def test_evaluator_applies_v2_before_census_without_mutation(self):
        result = self.evaluate()
        self.assertTrue(result['passed'], result['checks'])
        self.assertEqual(result['ufs_fgb_ready'], 1)
        self.assertEqual(result['fgb_ready_scopes'], 1)
        self.assertEqual(result['fgb_required_source_declarations'], 1)

    def test_changed_pdf_blocks_only_its_source_partition_and_preserves_other_ufs(self):
        am_source = copy.deepcopy(self.f.sources[2])
        am_source.update(id='am-em', uf='AM')
        am_inventory = copy.deepcopy(self.f.inventory[2])
        am_inventory.update(am_source)
        item = copy.deepcopy(self.f.items[2])
        item.update(id='item-am-em', source_id='am-em', curriculum_id='am-em', uf='AM')
        item['evidence'][0]['source_id'] = 'am-em'
        am_inventory['progressive_census'][0]['units'][0]['item_ids'] = [item['id']]
        sample = copy.deepcopy(self.f.samples[2])
        sample.update(item_id=item['id'], source_id='am-em', uf='AM')
        outside = dict(am_source, id='am-itinerario', local_path='am-itinerario.pdf')
        self.f.sources.extend([am_source, outside])
        self.f.inventory.extend([am_inventory, copy.deepcopy(outside)])
        self.f.items.append(item)
        self.f.samples.append(sample)
        self.review['required_ufs'] = list(UFS)
        self.review['sources'].extend([self.entry(am_source, 'mixed'), self.entry(outside, 'outside_fgb')])
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        pdf = self.f.root / outside['local_path']
        original = (self.f.root / am_source['local_path']).read_bytes()
        pdf.write_bytes(original)

        baseline = self.evaluate(UFS)
        self.assertEqual(baseline['delivery_scope']['reviewed_ufs'], ['AM', 'SP'])
        self.assertEqual(baseline['ufs_fgb_ready'], 2)
        pdf.write_bytes(original + b'\n% changed on disk\n')

        result = self.evaluate(UFS)
        scope = result['delivery_scope']
        self.assertFalse(result['passed'])
        self.assertEqual(result['ufs_required'], 27)
        self.assertEqual(result['ufs_fgb_ready'], 1)
        self.assertEqual([row['uf'] for row in result['coverage'] if row['fgb_ready']], ['SP'])
        self.assertEqual(scope['status'], 'pending')
        self.assertTrue(scope['source_partition_validated'])
        self.assertEqual(scope['reviewed_ufs'], ['SP'])
        self.assertEqual(scope['missing_source_ids'], ['am-itinerario'])
        self.assertEqual([row['source_id'] for row in scope['deferred_source_scopes']], ['sp-em-outside'])
        self.assertEqual(scope['issues'][0], {
            'issue': 'fgb_scope_source_artifact_hash_mismatch', 'severity': 'warning',
            'uf': 'AM', 'source_id': 'am-itinerario', 'manifest_path': 'am-itinerario.pdf',
            'observed_path': 'am-itinerario.pdf', 'expected_sha256': digest(original),
            'observed_sha256': digest(pdf.read_bytes()), 'action': 'inspect_against_pinned_pdf_using_working_copies',
        })
        self.assertIn('am-itinerario', next(row for row in result['scope_readiness']
                                          if row['uf'] == 'AM')['source_ids'])

    def test_unverified_supplement_stays_required_and_pending(self):
        self.source.update(document_type='complemento_curricular', local_path='changed.pdf')
        self.f.inventory[-1].update(self.source)
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.review['additional_fgb_sources'] = [self.source['id']]
        self.review['sources'][1]['scopes'][0]['part'] = 'fgb'
        (self.f.root / self.source['local_path']).write_bytes(b'%PDF-1.7\n% mismatched')
        result = self.evaluate()
        scope = result['delivery_scope']
        self.assertFalse(result['passed'])
        self.assertFalse(result['coverage'][0]['fgb_ready'])
        self.assertEqual(scope['status'], 'pending')
        self.assertEqual(scope['required_sources'], 2)
        self.assertEqual(scope['additional_fgb_sources'], [self.source['id']])
        self.assertEqual(scope['unverified_additional_fgb_sources'], [self.source['id']])
        self.assertEqual(scope['missing_source_ids'], [self.source['id']])
        self.assertIn(self.source['id'], result['scope_readiness'][0]['source_ids'])

    def test_additional_fgb_supplement_is_required_without_changing_metadata(self):
        self.source['document_type'] = 'complemento_curricular'
        self.f.inventory[-1]['document_type'] = 'complemento_curricular'
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.review['additional_fgb_sources'] = [self.source['id']]
        self.review['sources'][1]['scopes'][0]['part'] = 'fgb'
        scope = self.scope()
        self.assertEqual(scope['status'], 'reviewed')
        self.assertEqual(scope['additional_fgb_sources'], ['sp-em-outside'])
        report = inspect_progressive(self.f.bundle, self.f.inventory, ('SP',),
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: True, required_stages=('EM',),
            additional_em_source_ids=scope['additional_fgb_sources'])
        self.assertFalse(report['passed'])
        self.assertIn('sp-em-outside', report['scope_readiness'][0]['missing_learning_source_ids'])
        self.assertEqual(self.source['document_type'], 'complemento_curricular')
        self.review['sources'].pop()
        bad = self.scope()
        self.assertEqual(bad['status'], 'invalid')
        self.assertEqual(bad['additional_fgb_sources'], [])

    def test_addition_must_be_bound_supplement_and_cannot_be_outside(self):
        self.review['additional_fgb_sources'] = [self.source['id']]
        self.assertEqual(self.scope()['status'], 'invalid')
        self.source['document_type'] = 'complemento_curricular'
        self.f.inventory[-1]['document_type'] = 'complemento_curricular'
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.assertEqual(self.scope()['status'], 'invalid')

    def test_same_source_retains_fgb_component_and_skips_only_outside_samples(self):
        self.source['components'].append('Itinerário')
        self.f.inventory[-1]['components'].append('Itinerário')
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.envelope = core_scopes(self.f.inventory, ('SP',), ('EM',))
        outside = copy.deepcopy(self.review['sources'][1]['scopes'][0])
        outside['component'] = 'Itinerário'
        self.review['sources'][1]['scopes'][0]['part'] = 'fgb'
        self.review['sources'][1]['scopes'].append(outside)
        bad_sample = copy.deepcopy(self.f.samples[2])
        bad_sample.update(item_id='invalid-outside-sample', source_id=self.source['id'],
                          component='ITINERÁRIO', literal_text_in_page=False)
        self.f.samples.append(bad_sample)
        scope = self.scope()
        report = self.inspect(scope)
        self.assertFalse(report['passed'])  # Source's FGB component still lacks learning.
        self.assertFalse(any(error.get('item_id') == 'invalid-outside-sample' for error in report['errors']))
        self.assertTrue(any(row['issue'] == 'sample_outside_reviewed_fgb_partition' for row in report['pending']))
        self.assertEqual(report['scope_readiness'][0]['source_ids'], ['sp-EM', 'sp-em-outside'])

    def test_normalized_component_collision_cannot_split_same_proof(self):
        self.source['components'].append('COMPONENTE')
        self.f.inventory[-1]['components'].append('COMPONENTE')
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.envelope = core_scopes(self.f.inventory, ('SP',), ('EM',))
        retained = copy.deepcopy(self.review['sources'][1]['scopes'][0])
        retained.update(component='COMPONENTE', part='fgb')
        self.review['sources'][1]['scopes'].append(retained)
        scope = self.scope()
        self.assertEqual(scope['status'], 'invalid')
        self.assertEqual(scope['deferred_source_scopes'], [])

    def test_full_progressive_cannot_receive_fgb_partition(self):
        with self.assertRaises(ValueError):
            inspect_progressive(self.f.bundle, self.f.inventory, ('SP',),
                source_scope_exclusions=self.scope()['deferred_source_scopes'])

    def test_additional_fgb_source_cannot_reclassify_candidate_metadata(self):
        self.f.inventory[-1]['document_type'] = 'complemento_curricular'
        self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
        self.review['additional_fgb_sources'] = [self.source['id']]
        self.review['sources'][1]['scopes'][0]['part'] = 'fgb'
        scope = self.scope()
        self.assertEqual(scope['status'], 'invalid')
        self.assertEqual(scope['additional_fgb_sources'], [])
        self.source['document_type'] = 'complemento_curricular'
        for field in ('mandatory', 'include_in_corpus'):
            self.source[field] = False
            self.f.inventory[-1][field] = True
            self.review['inventory_sha256'] = digest(canonical(self.f.inventory))
            scope = self.scope()
            self.assertEqual(scope['status'], 'invalid')
            self.assertFalse(scope['source_partition_validated'])
            self.source.pop(field)
            self.f.inventory[-1].pop(field)


if __name__ == '__main__':
    unittest.main()
