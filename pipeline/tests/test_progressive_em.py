"""Isolated cumulative-corpus / EM acceptance checks; no real-data gate or DB."""
import copy
import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import pipeline.tests.test_progressive_delivery as fixtures

from progressive_delivery import (core_scopes, evaluate_progressive, inspect_progressive,
                                  negative_self_test)
from progressive_em_scope import canonical, digest, inspect_delivery_scope
import release_check


class ProgressiveEM(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ProgressiveDelivery()
        self.fixture.setUp()
        self.f = self.fixture

    def tearDown(self):
        self.f.tearDown()

    def inspect(self, required_ufs=('SP',)):
        return inspect_progressive(self.f.bundle, self.f.inventory, required_ufs,
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: True, dependency_evidence_reviewer=lambda *_: True,
            required_stages=('EM',))

    def scope_document(self, bundle_sha256):
        return {'schema': 'curriculos/em-delivery-scope/1', 'profile': 'progressive-em',
                'curriculum_part': 'formacao_geral_basica', 'publication': self.f.bundle['id'],
                'bundle_sha256': bundle_sha256, 'inventory_sha256': digest(canonical(self.f.inventory)),
                'required_ufs': ['SP'], 'reviewer': 'independent-fixture-reviewer',
                'method': 'independent-documentary-boundary-review', 'reviewed_at': '2026-11-16',
                'independent_of_extraction': True,
                'sources': [{'source_id': self.f.sources[2]['id'], 'artifact_sha256': self.f.sources[2]['sha256'],
                    'scopes': [{'component': 'Componente', 'part': 'fgb',
                                'rationale': 'The source defines this FGB learning section.',
                                'evidence': [{'source_id': self.f.sources[2]['id'], 'page': 1,
                                              'excerpt': 'EF01CI01'}]}]}]}

    def evaluate(self, scope=True):
        path = self.f.root / 'beta.json'
        raw = json.dumps(self.f.bundle).encode()
        path.write_bytes(raw)
        path.with_suffix('.json.sha256').write_text(digest(raw))
        scope_path, scope_sha = None, None
        if scope:
            scope_path = self.f.root / 'scope.json'
            scope_raw = canonical(self.scope_document(digest(raw)))
            scope_path.write_bytes(scope_raw)
            scope_sha = digest(scope_raw)
        with patch('progressive_delivery.verify_literal_attestation',
                   side_effect=lambda *_args, position_only=False: position_only):
            return evaluate_progressive(self.f.bundle, path, self.f.inventory, self.f.root,
                ('SP',), profile='progressive-em', delivery_scope_path=scope_path,
                delivery_scope_sha256=scope_sha)

    def test_em_keeps_cumulative_corpus_and_defers_documentary_completion(self):
        before = copy.deepcopy(self.f.bundle)
        self.f.inventory[0].pop('progressive_census')
        self.f.inventory[1].pop('progressive_census')
        self.f.samples[0]['literal_text_in_page'] = False
        report = self.evaluate()
        self.assertTrue(report['passed'], report['checks'])
        self.assertEqual(report['profile'], 'progressive-em')
        self.assertEqual(report['required_stages'], ['EM'])
        self.assertEqual(report['deferred_stages'], ['EI', 'EF'])
        self.assertEqual(report['required_scopes'], 1)
        self.assertEqual(len(report['deferred_scopes']), 2)
        self.assertTrue(report['coverage'][0]['fgb_ready'])
        self.assertNotIn('ready', report['coverage'][0])
        # Gate is a view: it never deletes/reassigns stored items or positions.
        self.assertEqual(self.f.bundle['items'], before['items'])
        self.assertEqual(self.f.bundle['sources'], before['sources'])
        self.assertEqual(len(self.f.bundle['items']), 3)
        self.assertFalse(self.f.inspect()['passed'])

    def test_unreviewed_fgb_cannot_pass_or_claim_fgb_ufs(self):
        report = self.evaluate(scope=False)
        self.assertFalse(report['passed'])
        self.assertEqual(report['delivery_scope']['status'], 'pending')
        self.assertEqual(report['ufs_progressive_ready'], 1)
        self.assertEqual(report['ufs_fgb_ready'], 0)
        self.assertFalse(report['coverage'][0]['fgb_ready'])
        self.assertEqual(report['delivery_scope']['inventory_mode'], 'conservative_full_em_envelope')

    def test_uf_without_em_remains_an_explicit_required_scope(self):
        report = self.inspect(('SP', 'TO'))
        self.assertFalse(report['passed'])
        missing = next(row for row in report['scope_readiness'] if row['uf'] == 'TO')
        self.assertEqual(missing['stage'], 'EM')
        self.assertIn('curricular_scope_inventory_missing', missing['issues'])

    def test_all_27_ufs_remain_required_by_default(self):
        report = inspect_progressive(self.f.bundle, self.f.inventory,
            literal_reviewer=lambda *_: True, census_evidence_reviewer=lambda *_: True,
            position_reviewer=lambda *_: True, required_stages=('EM',))
        self.assertEqual(report['ufs_required'], 27)
        self.assertEqual(len(report['coverage']), 27)
        self.assertFalse(report['passed'])

    def test_missing_em_cannot_be_filled_by_ef(self):
        self.f.bundle['items'] = self.f.items[:2]
        report = self.inspect()
        self.assertFalse(report['passed'])
        self.assertIn('structured_learning_missing', report['scope_readiness'][0]['issues'])

    def test_ef_structural_defects_remain_global_blockers(self):
        self.f.items[1]['positions'][0]['stage'] = 'EM'
        self.assertFalse(self.evaluate()['passed'])
        self.f.items[1]['positions'][0]['stage'] = 'EF'
        self.f.items[1]['parent_id'] = 'missing-parent'
        report = self.evaluate()
        self.assertFalse(report['passed'])
        self.assertIn('dangling_or_cyclic_parent', str(report['checks']))

    def dependency(self, affected):
        source = self.f.inventory[1]
        source['expected_related_documents'] = [{'related_source_id': 'missing-supplement',
            'artifact_sha256': 'a' * 64, 'evidence': [{'source_id': source['id'], 'page': 1, 'excerpt': 'EF01CI01'}],
            'progressive_core_review': {'essential': True, 'actor_id': 'reviewer', 'method': 'documentary review',
                'rationale': 'Bounded documentary dependency', 'affected_scopes': affected}}]

    def test_verified_ef_only_dependency_is_deferred_against_full_inventory(self):
        self.dependency([{'stage': 'EF', 'component': 'Componente'}])
        report = self.inspect()
        self.assertTrue(report['passed'], report['errors'])
        self.assertEqual(report['deferred_dependencies'][0]['affected_scopes'][0]['stage'], 'EF')
        self.assertFalse(self.f.inspect()['passed'])

    def test_em_or_cross_stage_dependency_keeps_blocking(self):
        for affected in ([{'stage': 'EM', 'component': 'Componente'}],
                         [{'stage': 'EF', 'component': 'Componente'}, {'stage': 'EM', 'component': 'Componente'}]):
            with self.subTest(affected=affected):
                self.dependency(affected)
                report = self.inspect()
                self.assertFalse(report['passed'])
                self.assertIn('essential_dependency_unavailable_or_unbound', str(report['errors']))

    def test_ambiguous_or_invented_dependency_is_not_deferred(self):
        for affected in ([], [{'stage': 'EF', 'component': 'Invented'}]):
            self.dependency(affected)
            report = self.inspect()
            self.assertFalse(report['passed'])
            self.assertFalse(report['deferred_dependencies'])
        self.f.inventory[1]['expected_related_documents'][0].pop('progressive_core_review')
        self.assertFalse(self.inspect()['passed'])

    def test_scope_review_cannot_exclude_sources_or_mutate_any_record(self):
        scope_path = self.f.root / 'scope.json'
        scopes = core_scopes(self.f.inventory, ('SP',), ('EM',))
        before = copy.deepcopy(self.f.inventory)
        def run(review, expected=None, verifier=lambda *_: True):
            raw = canonical(review)
            scope_path.write_bytes(raw)
            return inspect_delivery_scope(self.f.root, scope_path, expected or digest(raw), self.f.inventory,
                self.f.bundle, 'b' * 64, scopes, ('SP',), verifier)
        good = self.scope_document('b' * 64)
        self.assertEqual(run(good)['status'], 'reviewed')
        variants = [dict(good, sources=[]), dict(good, publication='other'),
                    dict(good, inventory_sha256='0' * 64), dict(good, required_ufs=[]),
                    dict(good, sources=good['sources'] * 2), dict(good, excluded_sources=['sp-EM'])]
        changed = copy.deepcopy(good)
        changed['sources'][0]['scopes'][0]['part'] = 'outside_fgb'
        variants.append(changed)
        changed = copy.deepcopy(good)
        changed['sources'][0]['scopes'][0]['component'] = 'Invented'
        variants.append(changed)
        for variant in variants:
            with self.subTest(variant=variant):
                self.assertEqual(run(variant)['status'], 'invalid')
        self.assertEqual(run(good, '0' * 64)['status'], 'invalid')
        self.assertEqual(run(good, verifier=lambda *_: False)['status'], 'invalid')
        self.assertEqual(self.f.inventory, before)

    def test_unknown_stages_and_old_profile_scope_override_are_rejected(self):
        for stages in ((), ('NO',), ('EM', 'EM')):
            with self.assertRaises(ValueError):
                inspect_progressive(self.f.bundle, self.f.inventory, ('SP',), required_stages=stages)
        with self.assertRaises(ValueError):
            evaluate_progressive(self.f.bundle, self.f.root / 'x', self.f.inventory, self.f.root,
                                 delivery_scope_path='scope.json')

    def test_negative_control_runs_for_em_and_complete_progressive(self):
        self.assertTrue(negative_self_test()['passed'])
        self.assertTrue(negative_self_test(('EM',))['passed'])

    def test_cli_creates_new_report_parent_and_refuses_overwrite_before_evaluation(self):
        output = self.f.root / 'new-run/reports/em.json'
        argv = ['release_check.py', '--profile', 'progressive-em', '--bundle',
                str(self.f.root / 'existing.json'), '--output', str(output)]
        report = {'passed': False, 'profile': 'progressive-em', 'publication': 'fixture',
                  'checks': [], 'coverage': []}
        with patch.object(release_check, 'ROOT', self.f.root.resolve()), patch.object(sys, 'argv', argv), \
                patch.object(release_check, 'read_checker_publication', return_value={}), \
                patch.object(release_check, 'load_sources', return_value=[]), \
                patch.object(release_check, 'evaluate', return_value=report) as evaluate, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(release_check.main(), 1)
            self.assertEqual(json.loads(output.read_text()), report)
            self.assertEqual(evaluate.call_args.args[5], 'progressive-em')
            evaluate.reset_mock()
            with self.assertRaises(SystemExit) as raised:
                release_check.main()
            self.assertEqual(raised.exception.code, 2)
            evaluate.assert_not_called()
            self.assertEqual(json.loads(output.read_text()), report)


if __name__ == '__main__':
    unittest.main()
