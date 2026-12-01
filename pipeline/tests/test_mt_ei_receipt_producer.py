import unittest
import json
import tempfile
from pathlib import Path
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from mt_ei_receipt_producer import (build_mt_metadata, write_reviewed_mt_payload,
    prepare_reviewed_mt_payload, apply_existing_age_delta, normalize_six_age_positions, _object_hash, SOURCE,
    _BASE_SHA, _LOADED_CODE_HASHES, _PDF_SHA, _TEXT_PROOF_SHA, _AGE_SHARD_SHA)


class MtMetadataTests(unittest.TestCase):
    def setUp(self):
        self.source = {'id': SOURCE, 'uf': 'MT', 'sha256': 'a' * 64}
        self.br = {'id': 'br-bncc-2018', 'uf': 'BR'}
        self.item = {'id': 'mt-1', 'source_id': SOURCE, 'uf': 'MT', 'code': 'EI02TS01',
                     'text': 'Texto', 'positions': [{'stage': 'EI', 'component': 'TS'}],
                     'evidence': [{'source_id': SOURCE, 'page': 43, 'excerpt': 'Texto'}]}
        self.manifest = {'id': 'base', 'sources': [self.source, self.br],
                         'coverage': [{'source_ids': [SOURCE], 'ready': True, 'reconciled': True}],
                         'source_reconciliation': [{'source_id': SOURCE}, {'source_id': self.br['id']}],
                         'schema_version': '1', 'schema_path': 'schema', 'schema_sha256': 'c' * 64,
                         'extraction_revision': '1', 'mapping_revision': '1', 'rights': {}}
        self.parts = {'target_source_ids': [SOURCE], 'context_source_ids': [self.br['id']],
                      'items': [self.item], 'relations': []}

    def age_fixture(self):
        items = [{'id': f'mt-{i}', 'source_id': SOURCE, 'uf': 'MT', 'code': f'C{i}',
                  'text': f'Texto {i}', 'positions': [{'age_group': None, 'stage': 'EI'}]}
                 for i in range(87)]
        changes = []
        for before in items:
            after = deepcopy(before)
            after['positions'][0].update(age_group='Bebês', position_origin='explicit_printed_table_header')
            changes.append({'id':before['id'], 'before_sha256':_object_hash(before),
                            'after_sha256':_object_hash(after), 'after':after})
        delta = {'schema':'mt-ei-existing-age-delta-draft/1', 'status':'draft_not_ingestible',
                 'base_manifest_sha256':_BASE_SHA, 'pdf_sha256':_PDF_SHA,
                 'text_proof_sha256':_TEXT_PROOF_SHA, 'shard_sha256':_AGE_SHARD_SHA,
                 'schema_sha256':'c'*64, 'changes':changes}
        parts = {'items':items + [{**self.item, 'id':'six-addition'}, {'id':'national', 'source_id':self.br['id']}],
                 'relations':[{'id':'relation', 'members':[{'item_id':'mt-0'}]}]}
        return parts, delta

    def six_fixture(self):
        items=[]
        for age, group, label in [('02','Crianças bem pequenas','Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'),
                                  ('03','Crianças pequenas','Crianças pequenas (4 anos a 5 anos e 11 meses)')]:
            for number in range(1,4):
                item=deepcopy(self.item); item['id']=f'six-{age}-{number}'; item['code']=f'EI{age}TS0{number}'
                item['positions']=[{'stage':'EI','component':'TS','age_group':label,
                                    'position_origin':'explicit_printed_table_header',
                                    'position_evidence':{'source_id':SOURCE,'page':43,'excerpt':label}}]
                items.append(item)
        return items

    def test_six_additions_normalize_search_group_preserving_evidence(self):
        items=self.six_fixture(); parts={'items':deepcopy(items), 'relations':[{'id':'relation'}]}
        result, changes=normalize_six_age_positions(parts, {'additions':items}, validate=lambda _: None)
        self.assertEqual(len(changes),6)
        self.assertEqual(result['items'][0]['positions'][0]['age_group'],'Crianças bem pequenas')
        self.assertEqual(result['items'][0]['positions'][0]['age_label'],items[0]['positions'][0]['age_group'])
        self.assertEqual(result['items'][0]['positions'][0]['position_evidence'],items[0]['positions'][0]['position_evidence'])
        self.assertEqual(result['relations'],parts['relations'])
        self.assertEqual(parts['items'],items)
        bad=deepcopy(parts); bad['items'][0]['positions'][0]['position_evidence']['page']=44
        with self.assertRaisesRegex(ValueError,'preimage mismatch'):
            normalize_six_age_positions(bad, {'additions':items},validate=lambda _: None)
        bad_draft=deepcopy(items); bad_draft[0]['positions'][0]['position_evidence']['excerpt']='incorrect'
        with self.assertRaisesRegex(ValueError,'header binding mismatch'):
            normalize_six_age_positions({'items':bad_draft}, {'additions':bad_draft},validate=lambda _: None)

    def test_age_delta_combines_existing_with_six_item_scope_without_losing_relations(self):
        parts, delta = self.age_fixture(); original = deepcopy(parts)
        validated = []
        result, ids = apply_existing_age_delta(parts, delta, schema_sha='c'*64,
                                               validate=lambda item: validated.append(item['id']))
        self.assertEqual(len(ids), 87)
        self.assertEqual(set(validated), ids)
        self.assertEqual(result['relations'], original['relations'])
        self.assertEqual(result['items'][-2:], original['items'][-2:])
        self.assertEqual(result['items'][0]['positions'][0]['age_group'], 'Bebês')
        self.assertEqual(parts, original)

    def test_age_delta_rejects_preimage_and_out_of_scope_postimage_changes(self):
        parts, delta = self.age_fixture()
        changed = deepcopy(parts); changed['items'][0]['text'] = 'alterado'
        with self.assertRaisesRegex(ValueError, 'preimage or postimage'):
            apply_existing_age_delta(changed, delta, schema_sha='c'*64, validate=lambda _: None)
        changed = deepcopy(delta); changed['changes'][0]['after']['text'] = 'alterado'
        changed['changes'][0]['after_sha256'] = _object_hash(changed['changes'][0]['after'])
        with self.assertRaisesRegex(ValueError, 'preimage or postimage'):
            apply_existing_age_delta(parts, changed, schema_sha='c'*64, validate=lambda _: None)

    def test_age_delta_rejects_missing_duplicate_or_unbound_inputs_and_schema_failure(self):
        parts, delta = self.age_fixture()
        for mutate in (lambda d: d['changes'].pop(),
                       lambda d: d['changes'].__setitem__(1, deepcopy(d['changes'][0])),
                       lambda d: d.__setitem__('pdf_sha256', 'bad')):
            changed = deepcopy(delta); mutate(changed)
            with self.assertRaises(ValueError):
                apply_existing_age_delta(parts, changed, schema_sha='c'*64, validate=lambda _: None)
        with self.assertRaisesRegex(ValueError, 'target missing'):
            apply_existing_age_delta({**parts, 'items':parts['items'][1:]}, delta,
                                     schema_sha='c'*64, validate=lambda _: None)
        def reject(_): raise ValueError('schema rejects')
        with self.assertRaisesRegex(ValueError, 'schema rejects'):
            apply_existing_age_delta(parts, delta, schema_sha='c'*64, validate=reject)

    def build(self, manifest=None, parts=None):
        # The exact base ID is pinned by the producer's control input.
        from mt_ei_receipt_producer import _PUBLICATION
        manifest = deepcopy(manifest or self.manifest)
        manifest['id'] = _PUBLICATION
        return build_mt_metadata(manifest, deepcopy(parts or self.parts), created_at='2026-11-05T00:00:00Z',
                                 guarded_fingerprint={'version': 1}, provenance={'base': _BASE_SHA})

    def test_metadata_keeps_coverage_pending_and_no_fabricated_samples(self):
        metadata = self.build()
        self.assertEqual(metadata['verification']['samples'], [])
        self.assertFalse(metadata['national_release_ready'])
        self.assertFalse(metadata['coverage'][0]['ready'])
        self.assertFalse(metadata['source_reconciliation'][0]['whole_source_reconciled'])
        self.assertEqual(metadata['target_source_ids'], [SOURCE])

    def test_rejects_wrong_context_and_missing_anchor(self):
        bad = deepcopy(self.parts)
        bad['context_source_ids'] = []
        with self.assertRaisesRegex(ValueError, 'source scope mismatch'):
            self.build(parts=bad)
        bad = deepcopy(self.parts)
        bad['items'][0]['evidence'] = []
        with self.assertRaisesRegex(ValueError, 'anchor missing'):
            self.build(parts=bad)

    def test_rejects_outside_coverage_dependency(self):
        manifest = deepcopy(self.manifest)
        manifest['coverage'].append({'source_ids': ['outside'],
            'expected_parts': [{'source_id': 'outside', 'related_source_id': SOURCE}]})
        with self.assertRaisesRegex(ValueError, 'related-source coverage'):
            self.build(manifest=manifest)

    def test_writer_requires_exact_claim_and_code_provenance(self):
        payload = {'plan': {'id': 'expected'}, 'items': [], 'relations': [],
                   'metadata': {'reviewed_delta_provenance': {'producer_code_sha256': deepcopy(_LOADED_CODE_HASHES)}}}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            write_reviewed_mt_payload(SimpleNamespace(plan={'id': 'other'}), payload)
        tampered = deepcopy(payload)
        tampered['metadata']['reviewed_delta_provenance']['producer_code_sha256'] = {}
        with self.assertRaisesRegex(ValueError, 'binding mismatch'):
            write_reviewed_mt_payload(SimpleNamespace(plan=payload['plan']), tampered)
        with patch('mt_ei_receipt_producer.write_claimed_receipt', return_value=('manifest', 'hash')) as writer:
            self.assertEqual(write_reviewed_mt_payload(SimpleNamespace(plan=payload['plan']), payload), ('manifest', 'hash'))
            writer.assert_called_once()

    def test_changed_pdf_rejected_before_scope_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = json.dumps({'sources': []}).encode()
            (root / 'manifest').write_bytes(manifest)
            (root / 'pdf').write_bytes(b'changed')
            import hashlib
            with patch.multiple('mt_ei_receipt_producer', _BASE_PATH='manifest',
                                _BASE_SHA=hashlib.sha256(manifest).hexdigest(),
                                _PDF_PATH='pdf', _PDF_SHA='0' * 64), \
                    patch('mt_ei_receipt_producer.prepare_pinned_parts') as collect:
                with self.assertRaises(ValueError):
                    prepare_reviewed_mt_payload(root, created_at='2026-11-05T00:00:00Z')
                collect.assert_not_called()

    def test_preparation_invalidates_changed_samples_and_plans_combined_parts(self):
        import hashlib
        import mt_ei_receipt_producer as producer
        parts, delta = self.age_fixture()
        schema = b'{"$defs":{}}'; pdf = b'synthetic-pdf'
        six=self.six_fixture(); six_delta = json.dumps({'additions':six}).encode()
        parts['items'] = parts['items'][:87] + deepcopy(six) + parts['items'][-1:]
        schema_sha = hashlib.sha256(schema).hexdigest()
        pdf_sha = hashlib.sha256(pdf).hexdigest()
        delta['pdf_sha256'] = pdf_sha; delta['schema_sha256'] = schema_sha
        age = json.dumps(delta).encode()
        source = {**self.source, 'local_path':'pdf', 'sha256':pdf_sha}
        manifest = {**self.manifest, 'id':producer._PUBLICATION,
                    'sources':[source, self.br], 'schema_path':'schema', 'schema_sha256':schema_sha,
                    'verification':{'samples':[{'item_id':'mt-0','source_id':SOURCE},
                                                {'item_id':'unaffected','source_id':SOURCE}]}}
        base = json.dumps(manifest).encode()
        files = {'base':base, 'pdf':pdf, 'age':age, 'six':six_delta, 'schema':schema}
        hashes = {k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
        # The synthetic proposal must be bound to the synthetic base itself.
        delta['base_manifest_sha256'] = hashes['base']
        age = json.dumps(delta).encode(); files['age']=age; hashes['age']=hashlib.sha256(age).hexdigest()
        parts['target_source_ids']=[SOURCE]; parts['context_source_ids']=[self.br['id']]
        parts['relations']=[{'id':'relation', 'members':[{'item_id':'mt-0'}], 'evidence':[{'source_id':SOURCE}]}]
        def fake_read(_root, path, expected, _size, _limit):
            raw=files[path]
            if hashlib.sha256(raw).hexdigest()!=expected: raise ValueError('checksum mismatch')
            return raw
        def metadata(_manifest, _parts, *, provenance, **_kwargs):
            return {'publication_kind':'source_update_receipt','target_source_ids':[SOURCE],
                    'reviewed_delta_provenance':provenance,'verification':{'samples':[]}}
        with tempfile.TemporaryDirectory() as directory, \
             patch.multiple(producer, _BASE_PATH='base', _BASE_SHA=hashes['base'],
                            _PDF_PATH='pdf', _PDF_SHA=pdf_sha, _DELTA_PATH='six', _DELTA_SHA=hashes['six'],
                            _AGE_DELTA_PATH='age', _AGE_DELTA_SHA=hashes['age']), \
             patch.object(producer, '_read_verified', side_effect=fake_read), \
             patch.object(producer, 'prepare_pinned_parts', return_value=parts), \
             patch.object(producer, 'Draft202012Validator') as validator, \
             patch.object(producer, 'guarded_producer_fingerprint', return_value={}), \
             patch.object(producer, 'build_mt_metadata', side_effect=metadata):
            result=producer.prepare_reviewed_mt_payload(Path(directory),created_at='2026-11-05T00:00:00Z')
            self.assertEqual(validator.return_value.validate.call_count,93)
            self.assertEqual(result['plan']['item_count'],94)
            self.assertEqual(result['plan']['relation_count'],1)
            self.assertEqual(result['relations'],parts['relations'])
            invalidated=result['metadata']['reviewed_delta_provenance']['invalidated_position_samples']
            self.assertEqual([entry['item_id'] for entry in invalidated],['mt-0'])
            self.assertEqual(invalidated[0]['status'],'pending_position_revalidation')
            self.assertEqual(result['metadata']['verification']['samples'],[])
            self.assertEqual(len(result['metadata']['reviewed_delta_provenance']['six_age_representation_changes']),6)


if __name__ == '__main__':
    unittest.main()
