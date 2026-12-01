#!/usr/bin/env python3
"""Prepara proposta NÃO ingerível; não altera o candidato nem aprova amostras."""
import copy
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
AUDIT = ROOT / 'var/jobs/al-p83-global-reference-20261105/references.json'
PDF = ROOT / 'data/raw/AL/al-recal-ei-2019.pdf'
PINS = {'manifest':'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
        'audit':'95da6c2e7cd964c0559fec453605e4a12e95162da3c7852190ee6ba094adb6e8',
        'pdf':'2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11'}
OLD='ca:al-recal-ei-2019:4481ec5f003837ed8418'
KEEP='ca:al-recal-ei-2019:e72574c3b61bf7bdd410'
BR='ca:br-bncc-2018:EI01EO01'
RELS={'ca:relation:b22ed726054350ab0f2f29d5':'literal-national-code',
      'ca:relation:fb769f199a4a5a4d517390e5':'al-ei-national-code-convention'}
def digest(raw): return hashlib.sha256(raw).hexdigest()
def canonical(obj): return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def assert_item(item, item_id):
    assert item['id']==item_id and item['source_id']=='al-recal-ei-2019' and item['uf']=='AL'
    assert item['kind']=='objetivo_aprendizagem' and item['code']=='EI01EO01'
    assert len(item['evidence'])==1 and item['evidence'][0]['page']==83

def plan(old,keep,relations,sample):
    assert_item(old,OLD); assert_item(keep,KEEP)
    assert old['text']!=keep['text'] and len(old['text'].encode())>2000
    assert keep['text']=='Perceber que suas ações têm efeitos nas outras crianças e nos adultos.'
    assert sample['item_id']==OLD and sample['source_id']=='al-recal-ei-2019' and sample['page']==83 and 'multiple_codes_in_cell' in sample['extraction_flags']
    assert {r['id'] for r in relations} == set(RELS) and len(relations)==2
    edits=[]
    for relation in relations:
        assert relation['rule_id']==RELS[relation['id']] and relation['relation_type']=='referencia_nacional'
        members=relation['members']
        assert len(members)==3 and [m['item_id'] for m in members]==[BR,OLD,KEEP]
        assert [m['role'] for m in members]==['target','source','source']
        assert len(relation['evidence'])==1
        post=copy.deepcopy(relation)
        post['members']=[m for m in post['members'] if m['item_id']!=OLD]
        # literal-national-code had the contaminated bbox/excerpt as evidence;
        # retain a faithful, already-existing evidence of the specific item.
        if relation['rule_id']=='literal-national-code':
            assert relation['evidence'][0]==old['evidence'][0]
            post['evidence']=copy.deepcopy(keep['evidence'])
        else:
            assert relation['evidence'][0]['source_id']=='al-recal-ei-2019' and relation['evidence'][0]['page']==80
        edits.append({'id':relation['id'],'preimage_sha256':digest(canonical(relation)),'postimage_sha256':digest(canonical(post)),
                      'preimage':relation,'postimage':post})
    return {'schema':'al-ei-p83-migration-draft-v1','status':'draft_not_ingestible',
        'base_manifest_sha256':PINS['manifest'],'pdf_sha256':PINS['pdf'],'reference_audit_sha256':PINS['audit'],
        'retire_item':{'id':OLD,'preimage_sha256':digest(canonical(old)),'preimage':old},
        'preserve_item':{'id':KEEP,'sha256':digest(canonical(keep))},'relation_edits':sorted(edits,key=lambda x:x['id']),
        'sample_action':{'original_sha256':digest(canonical(sample)),'original':sample,'action':'invalidate_and_reanchor_pending',
                         'candidate_item_id':KEEP,'approved':False,'reason':'multiple_codes_in_cell; old item aggregates distinct cells'},
        'limitations':['Proposal does not mutate or delete an item, publication, relation or sample',
                       'Requires semantic migration review, full source receipt, reference integrity and outside-target preservation',
                       'Historic nested verification and retained bundles remain untouched','No claim of beta acceptance']}

def load():
    raw=BASE.read_bytes(); assert digest(raw)==PINS['manifest']
    ar=AUDIT.read_bytes(); assert digest(ar)==PINS['audit'] and digest(PDF.read_bytes())==PINS['pdf']
    m=json.loads(raw); a=json.loads(ar)
    assert a['target_id']==OLD and a['manifest_sha256']==PINS['manifest']
    assert a['counts']=={'items':207285,'relations':57423} and len(a['parts'])==75
    assert sorted((h['kind'],h['record_id'],h['locations']) for h in a['record_hits'])==sorted([
        ('items',OLD,['$.id']),('relations',list(RELS)[0],['$.members[1].item_id']),('relations',list(RELS)[1],['$.members[1].item_id'])])
    rows={}
    for part in m['parts']:
        if not part['path'].endswith(('items-00004.jsonl.gz','relations-00009.jsonl.gz','relations-00012.jsonl.gz')): continue
        data=(ROOT / part['path']).read_bytes(); assert digest(data)==part['sha256']
        decoded=gzip.decompress(data); assert digest(decoded)==part['decoded_sha256']
        objects=[json.loads(line) for line in decoded.splitlines()]; assert len(objects)==part['records']
        rows.update((x['id'],x) for x in objects if x.get('id') in {OLD,KEEP,*RELS})
    assert len(rows)==4
    samples=[s for s in m['verification']['samples'] if s.get('item_id')==OLD]; assert len(samples)==1
    return plan(rows[OLD],rows[KEEP],[rows[k] for k in RELS],samples[0])

if __name__=='__main__': print(json.dumps(load(),ensure_ascii=False,sort_keys=True,indent=2))
