#!/usr/bin/env python3
"""Reproduce TO proof with immutable inputs; controls rehash malicious changes."""
import copy,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from to_soft_hyphen_proof import verify_to_soft_hyphen_package
P=pathlib.Path(__file__).resolve().parent
paths={'candidate':P/'soft-hyphen-delta-candidate.json','binding':P/'eca-binding.json','receipt':ROOT/'data/manifests/reconciliation/to-dct-ei.json','denominator':ROOT/'docs/evidence/source-audit-to/independent-source-denominator.json','source_sidecar':ROOT/'data/manifests/uncoded/to-ei-rights-v3-items.json','review_a':ROOT/'var/jobs/to-soft-hyphen-peer-a-20261105/peer-review.json','review_b':ROOT/'var/jobs/to-ei-review-b-20261105/peer-review.json','pdf':ROOT/'data/raw/TO/to-dct-ei.pdf'}
pins={'candidate':'0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732','binding':'a1b34cf05b993eafe36625c4208b8d72f0276d3d950b2c6d8778a21641681cef','receipt':'19a3ce06dc99b4f39c1ebe0594284603c4fa9fc69db251473120f2ed3f684d68','denominator':'d18c1d7082429a50544412e7bb16927d4e2c1750a8542e1b4b073b86d2abef4d','source_sidecar':'3e15a87ca5489c9afd5b6aca6e9aa2970e0ff6fe391d32fe168534ac9e1beeab','review_a':'f4898d01dbe96fb10adb1fa1a58c8f55c02c2406205d8a4d373ad9336c4eb486','review_b':'5d8d71229039d1cb96c47b7e8996c562226cf049f01be7cfeacf2615f3188372','pdf':'42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc'}
def sha(data):return hashlib.sha256(data).hexdigest()
def enc(data):return json.dumps(data,ensure_ascii=False,sort_keys=True).encode()
blobs={k:p.read_bytes() for k,p in paths.items()}
if any(sha(blobs[k])!=v for k,v in pins.items()):raise ValueError('input checksum mismatch')
def verify(payload):return verify_to_soft_hyphen_package(**{k+'_bytes':v for k,v in payload.items()},expected_hashes={k:sha(v) for k,v in payload.items()})
result=verify_to_soft_hyphen_package(**{k+'_bytes':v for k,v in blobs.items()},expected_hashes=pins)
if (result['verified_objectives'],result['verified_changes'],result['verified_spans'])!=(93,88,190):raise ValueError('unexpected review scope')
base={k:json.loads(v) for k,v in blobs.items() if k!='pdf'}
def repack(values):
 data=dict(blobs);data['candidate']=enc(values['candidate']);candidate_sha=sha(data['candidate'])
 for k in ('review_a','review_b'):
  review=values[k];review['candidate_sha256']=candidate_sha;data[k]=enc(review)
 return data

def mutate_lexical(x):
 entry=next(e for e in x['candidate']['entries'] if e['code']=='EI02EO04');entry['proposed_text']=entry['proposed_text'].replace('compreendê-los','compreendêlos');entry['proposed_sha256']=sha(entry['proposed_text'].encode());peer=next(e for e in x['review_a']['items'] if e['code']==entry['code']);peer['proposed_sha256']=entry['proposed_sha256']
def mutate_bbox(x):x['candidate']['entries'][0]['literal_evidence'][0]['bbox']=[0,0,1,1]
def mutate_decision(x):x['review_b']['items'][0]['decisions'][0]['joined']='palavra-forjada'
def omit(x):x['candidate']['entries'].pop();x['candidate']['changed_item_count']-=1
controls={'ordinary_hyphen_removed':mutate_lexical,'source_bbox_forged':mutate_bbox,'peer_decision_forged':mutate_decision,'objective_omitted':omit,'same_reviewer':lambda x:x['review_b'].update(actor_id=x['review_a']['actor_id'])}
results={}
for name,mutation in controls.items():
 value=copy.deepcopy(base);mutation(value)
 try:verify(repack(value))
 except ValueError as error:results[name]=str(error)
 else:raise ValueError('negative control accepted '+name)
print(json.dumps({'input_sha256':pins,'module_sha256':sha((ROOT/'pipeline/to_soft_hyphen_proof.py').read_bytes()),'result':result,'negative_controls_rehashed_and_rejected':results,'passed':True,'limitations':['This is not a published artifact or an ingestion proof.','Textual/visual reviews are automated and do not imply human review or national acceptance.','Approval of all target items, samples, outside-source preservation and guarded integration remain separate.']},ensure_ascii=False,indent=2))
