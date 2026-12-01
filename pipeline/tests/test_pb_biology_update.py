"""Isolated behavior tests for the in-memory PB source-delta transformer."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'pipeline'))
from distribution import canonical
from pb_biology_update import _assemble_delta,_sha,SOURCE_ID,SOURCE_SHA,PREFIX,SPLIT_KEY,ADDED_KEY,HYPHEN_KEYS,NEIGHBOR_KEY,PARENT_KEY

D=ROOT/'docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105'

class BiologyUpdateTest(unittest.TestCase):
    def setUp(self):
        self.split=json.loads((D/'p322-delta-candidate.json').read_text())
        self.hyphens=json.loads((D/'p325-hyphen-delta-candidate.json').read_text())
        self.samples=json.loads((D/'biology-sample-sidecar.json').read_text())
        self.source={'id':SOURCE_ID,'uf':'PB','sha256':SOURCE_SHA}
        self.split_peer={'actor_id':'independent:split-peer','reviewed_at':'2026-11-05T00:00:00Z'}
        self.hyphen_peer={'actor_id':'independent:hyphen-peer','reviewed_at':'2026-11-05T00:00:00Z'}
        def finalized(rec):
            evidence=copy.deepcopy(rec['evidence']);evidence[0]['locator']=rec['locator']
            return {'id':PREFIX+rec['key'],'source_id':SOURCE_ID,'uf':'PB','structural_key':rec['key'],
                'text':rec['text'],'normalized_text':'old-normalized','code':rec.get('code'),'kind':rec['kind'],
                'parent_id':PREFIX+rec['parent_key'],'positions':copy.deepcopy(rec['positions']),
                'evidence':evidence,'source_order':rec['source_order'],'review_events':[],
                'canonical_text_policy':'original','extraction_status':'literal','technical_validation_status':'literal'}
        self.raw=[finalized(self.split['replacement']['preimage'])]+[finalized(c['preimage']) for c in self.hyphens['changes']]
        self.raw += [{'id':PREFIX+NEIGHBOR_KEY,'source_id':SOURCE_ID,'source_order':3018},
                     {'id':PREFIX+PARENT_KEY,'source_id':SOURCE_ID,'source_order':2900},
                     {'id':PREFIX+'pb-pcem-fgbx-biologia-linha-025-obj-02','source_id':SOURCE_ID,'source_order':3016}]
        for s in self.samples['samples']:
            self.raw.append({'id':s['item_id'],'source_id':SOURCE_ID,'uf':'PB','text':s['text'],
                'code':s['code'],'positions':copy.deepcopy(s['position']),'evidence':copy.deepcopy(s['evidence'])})
        preimages={i['id']:{'payload':copy.deepcopy(i),'semantic_sha256':_sha(canonical(i))} for i in self.raw}
        self.proof={'preimages':{'items':preimages},'split':self.split,'hyphens':self.hyphens,'sample_sidecar':self.samples,
            'split_peer':self.split_peer,'hyphen_peer':self.hyphen_peer,
            'pins':{'split_peer':'1'*64,'hyphen_peer':'2'*64,'hyphens':'3'*64,'hyphen_verification':'4'*64}}
    def run_batch(self):return _assemble_delta(self.raw,[],[],self.source,self.proof)
    def test_precise_output_does_not_mutate_inputs(self):
        before=copy.deepcopy(self.raw);proof=copy.deepcopy(self.proof);out=self.run_batch()
        self.assertEqual(before,self.raw);self.assertEqual(proof,self.proof);self.assertEqual(len(out['records']),4)
        self.assertEqual(out['kind'],'verified-source-delta-not-receipt')
        by={r['id']:r for r in out['records']}
        self.assertEqual(by[PREFIX+ADDED_KEY]['source_order'],3017.5)
        self.assertEqual(by[PREFIX+ADDED_KEY]['parent_id'],PREFIX+PARENT_KEY)
        for key in HYPHEN_KEYS:
            old=next(x for x in self.raw if x['id']==PREFIX+key);new=by[old['id']]
            for field in ('id','source_id','evidence','positions','parent_id','source_order','kind','code'):
                self.assertEqual(old.get(field),new.get(field))
        self.assertEqual(len(out['sample_drafts']),9);self.assertTrue(all(s['requires_successor_binding'] and s['literal_text_in_page'] is False for s in out['sample_drafts']))
    def test_changed_preimage_is_rejected(self):
        self.raw[0]['text']+=' corrupted'
        with self.assertRaises(ValueError):self.run_batch()
    def test_new_id_and_order_collisions_are_rejected(self):
        for extra in ({'id':PREFIX+ADDED_KEY,'source_id':SOURCE_ID}, {'id':'other','source_id':SOURCE_ID,'source_order':3017.5}):
            with self.subTest(extra=extra):
                self.raw.append(extra)
                with self.assertRaises(ValueError):self.run_batch()
                self.raw.pop()
    def test_existing_split_references_and_children_are_rejected(self):
        old=PREFIX+SPLIT_KEY
        with self.assertRaises(ValueError):_assemble_delta(self.raw,[{'members':[{'item_id':old}]}],[],self.source,self.proof)
        with self.assertRaises(ValueError):_assemble_delta(self.raw,[],[{'item_id':old}],self.source,self.proof)
        with self.assertRaises(ValueError):_assemble_delta(self.raw,[],[{'item_id':PREFIX+HYPHEN_KEYS[0]}],self.source,self.proof)
        self.raw.append({'id':'child','source_id':SOURCE_ID,'parent_id':old})
        with self.assertRaises(ValueError):self.run_batch()
    def test_bad_source_and_sample_are_rejected(self):
        self.source['sha256']='0'*64
        with self.assertRaises(ValueError):self.run_batch()
        self.source['sha256']=SOURCE_SHA;self.proof['sample_sidecar']['samples'][0]['text']='fabricated'
        with self.assertRaises(ValueError):self.run_batch()
    def test_missing_or_duplicate_stratum_fails(self):
        self.proof['sample_sidecar']['samples'].pop()
        with self.assertRaises(ValueError):self.run_batch()

    def test_typography_and_split_are_not_free_form(self):
        self.proof['hyphens']['changes'][0]['change']['after']='aplicalos'
        with self.assertRaises(ValueError):self.run_batch()
        self.proof['hyphens']['changes'][0]['change']['after']='aplicá-los'
        self.proof['split']['addition']['value']['text']='changed'
        with self.assertRaises(ValueError):self.run_batch()

if __name__=='__main__':unittest.main()
