import copy
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import jsonschema
import ro_em_p475_receipt_producer as m

class ProducerTests(unittest.TestCase):
    def setUp(self):
        self.ids=sorted(m.TARGETS)
        self.local=[{'id':i,'source_id':m.SOURCE,'uf':'RO','code':'X'+str(n),'text':'old','normalized_text':'old',
                     'evidence':[{'source_id':m.SOURCE,'page':475}], 'positions':[{'stage':'EM','area':'Natureza'}]}
                    for n,i in enumerate(self.ids)]
        self.local.append({'id':'outside','source_id':m.SOURCE,'text':'keep'})
        self.relations=[{'id':'r1','members':[{'item_id':self.ids[0],'role':'source'}],
                         'origin':'declaracao_fonte','publication_status':'documented_reference',
                         'technical_validation_status':'literal_code_checked','pedagogical_review_status':'not_reviewed'}]
        self.samples=[{'item_id':self.ids[0],'code':'X0','page':475,'literal_text_in_page':False}]
        changes=[]
        for old in self.local[:2]:
            new=copy.deepcopy(old);new['text']='new';new['normalized_text']='new'
            changes.append({'id':old['id'],'code':old['code'],'preimage':old,'postimage':new,
                            'preimage_sha256':m._hash(old),'postimage_sha256':m._hash(new)})
        self.proposal={'schema':'curriculos/ro-em-p475-proposal-v1','base_sha256':m.BASE_SHA,
                       'pdf_sha256':m.PDF_SHA,'changes':changes}
        rel=self.relations[0]; sample=self.samples[0]
        self.audit={'schema':'curriculos/ro-em-p475-binding-audit-v1','base_manifest_sha256':m.BASE_SHA,
                    'proposal_sha256':m.PROPOSAL_SHA,'target_children':[],
                    'target_occurrences':{i:1 for i in self.ids},
                    'affected_relations':[{'id':'r1','target_ids':[self.ids[0]],'sha256':m._hash(rel),
                         **{k:rel[k] for k in ('origin','publication_status','technical_validation_status','pedagogical_review_status')}}],
                    'affected_verification_samples':[{'item_id':sample['item_id'],'code':sample['code'],'page':475,
                                                       'literal_text_in_page':False,'sha256':m._hash(sample)}]}
    def run_apply(self,local=None,relations=None,samples=None,proposal=None,audit=None):
        return m.apply_reviewed(copy.deepcopy(self.local if local is None else local),
             copy.deepcopy(self.relations if relations is None else relations),copy.deepcopy(self.samples if samples is None else samples),
             copy.deepcopy(self.proposal if proposal is None else proposal),copy.deepcopy(self.audit if audit is None else audit))
    def test_exact_postimages_preserve_unaffected_and_relations_but_invalidate_sample(self):
        items,relations,affected=self.run_apply()
        self.assertEqual([x['text'] for x in items],['new','new','keep'])
        self.assertEqual(relations,self.relations)
        self.assertEqual(affected,self.audit['affected_verification_samples'])
        self.assertFalse(affected[0]['literal_text_in_page'])
    def test_reject_missing_duplicate_drift_and_unexpected_postimage_fields(self):
        for items in (self.local[1:],self.local+[self.local[0]]):
            with self.assertRaises(ValueError):self.run_apply(local=items)
        items=copy.deepcopy(self.local);items[0]['text']='drift'
        with self.assertRaisesRegex(ValueError,'preimage'):self.run_apply(local=items)
        proposal=copy.deepcopy(self.proposal);proposal['changes'][0]['postimage']['code']='changed'
        proposal['changes'][0]['postimage_sha256']=m._hash(proposal['changes'][0]['postimage'])
        with self.assertRaisesRegex(ValueError,'postimage'):self.run_apply(proposal=proposal)
    def test_reject_changed_relations_samples_and_children(self):
        r=copy.deepcopy(self.relations);r[0]['publication_status']='changed'
        with self.assertRaisesRegex(ValueError,'relation audit'):self.run_apply(relations=r)
        with self.assertRaisesRegex(ValueError,'sample audit'):self.run_apply(samples=[])
        a=copy.deepcopy(self.audit);a['target_children']=[{'id':'child'}]
        with self.assertRaisesRegex(ValueError,'binding audit'):self.run_apply(audit=a)
    def test_writer_claim_and_code_binding(self):
        payload={'plan':{'id':'p'},'metadata':{'reviewed_delta_provenance':{'producer_code_sha256':copy.deepcopy(m._LOADED)}},'items':[],'relations':[]}
        with patch.object(m,'write_claimed_receipt') as writer:
            with self.assertRaisesRegex(ValueError,'binding mismatch'):
                m.write_reviewed_ro_em_payload(SimpleNamespace(plan={'id':'other'}),payload)
            with patch.object(m,'_code_hashes',return_value={}):
                with self.assertRaisesRegex(ValueError,'binding mismatch'):
                    m.write_reviewed_ro_em_payload(SimpleNamespace(plan=payload['plan']),payload)
            writer.assert_not_called()
        with patch.object(m,'write_claimed_receipt',return_value=('manifest','hash')) as writer:
            self.assertEqual(m.write_reviewed_ro_em_payload(SimpleNamespace(plan=payload['plan']),payload),('manifest','hash'))
            writer.assert_called_once()

    def test_pinned_proposal_postimages_validate_learning_schema(self):
        root=Path(__file__).resolve().parents[2]
        raw=(root/m.PROPOSAL_PATH).read_bytes()
        self.assertEqual(m._sha(raw),m.PROPOSAL_SHA)
        proposal=json.loads(raw)
        schema_raw=(root/'data/schema/1.1.0.json').read_bytes()
        self.assertEqual(m._sha(schema_raw),proposal['schema_sha256'])
        schema=json.loads(schema_raw)
        validator=jsonschema.Draft202012Validator({**schema,'$ref':'#/$defs/Learning'})
        for change in proposal['changes']:
            self.assertEqual(m._hash(change['postimage']),change['postimage_sha256'])
            validator.validate(change['postimage'])

    def test_prepare_conservative_metadata_with_real_planner(self):
        source={'id':m.SOURCE,'uf':'RO','local_path':m.PDF_PATH,'sha256':m.PDF_SHA}
        national={'id':'br','uf':'BR'}
        manifest={'id':m.BASE,'sources':[source,national],
            'coverage':[{'source_ids':[m.SOURCE],'ready':True,'reconciled':True}],
            'source_reconciliation':[{'source_id':m.SOURCE},{'source_id':'br'}],
            'verification':{'samples':self.samples},'schema_path':'schema.json','schema_sha256':'c'*64,
            'schema_version':'1','extraction_revision':'1','mapping_revision':'1','rights':{}}
        base={'local':self.local,'relations':self.relations,'national_sources':['br'],
              'national':[{'id':'br-item','source_id':'br','uf':'BR'}]}
        contents={m.BASE_PATH:json.dumps(manifest).encode(),m.PDF_PATH:b'pdf',
                  m.PROPOSAL_PATH:json.dumps(self.proposal).encode(),m.AUDIT_PATH:json.dumps(self.audit).encode(),
                  'schema.json':b'{}'}
        def read(_root,path,_digest,_size,_limit): return contents[path]
        with patch.object(m,'_read_verified',side_effect=read), patch.object(m,'collect_verified_base',return_value=base), \
             patch.object(m,'guarded_producer_fingerprint',return_value={'version':1}):
            payload=m.prepare_reviewed_ro_em_payload(Path.cwd(),created_at='2026-11-05T00:00:00Z')
            meta=payload['metadata']; self.assertEqual(meta['verification']['samples'],[])
            self.assertFalse(meta['national_release_ready']); self.assertFalse(meta['coverage'][0]['ready'])
            self.assertEqual(payload['relations'],self.relations); self.assertEqual(payload['plan']['relation_count'],1)
            candidate=meta['reviewed_delta_provenance']['sample_revalidation_candidates'][0]
            self.assertEqual(candidate['status'],'pending_literal_and_position_revalidation')
            self.assertEqual(candidate['text_sha256'],m._sha(b'new'))
            with patch.object(m,'plan_receipt_resources',return_value={'relation_count':0}):
                with self.assertRaisesRegex(ValueError,'drop an affected relation'):
                    m.prepare_reviewed_ro_em_payload(Path.cwd(),created_at='2026-11-05T00:00:00Z')
        for fail_at in (1,2):
            reads={'pdf':0}
            def changed(_root,path,_digest,_size,_limit):
                if path==m.PDF_PATH:
                    reads['pdf']+=1
                    if reads['pdf']==fail_at: raise ValueError('artifact checksum mismatch')
                return contents[path]
            with patch.object(m,'_read_verified',side_effect=changed), patch.object(m,'collect_verified_base',return_value=base), \
                 patch.object(m,'guarded_producer_fingerprint',return_value={'version':1}), \
                 patch.object(m,'plan_receipt_resources') as planner:
                with self.assertRaisesRegex(ValueError,'checksum mismatch'):
                    m.prepare_reviewed_ro_em_payload(Path.cwd(),created_at='2026-11-05T00:00:00Z')
                planner.assert_not_called()

if __name__=='__main__': unittest.main()
