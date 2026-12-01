#!/usr/bin/env python3
"""Recheck v5-pinned sampled positions against vector rules without scanning ECA."""
import copy,hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from progressive_typographic_equivalence import make_typographic_sample_reviewer

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
report=HERE/'equivalence-gate-eca-verification-v5.json'
expected='603fd242926f9e4ec63906c4e45a28597b2cdd9e1f6d9db5bdb276e11a0dea61'
assert digest(report)==expected
baseline=json.loads(report.read_text());assert baseline['reviewed_items_passed']==19 and baseline['published_data_changed'] is False
pins=baseline['pins']
for pin in pins.values():assert digest(ROOT/pin['path'])==pin['sha256']
source={'id':baseline['source_id'],'sha256':baseline['source_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'}
assert digest(ROOT/source['local_path'])==source['sha256']
old=json.loads((ROOT/pins['sample']['path']).read_text());proposals=json.loads((ROOT/pins['candidate']['path']).read_text())
samples={s['item_id']:s for s in old['samples']};reviewer=make_typographic_sample_reviewer(ROOT);passed=0
for proposal in proposals['items']:
 s=copy.deepcopy(samples[proposal['item_id']]);s['text_sha256']=proposal['proposed_text_sha256'];s['literal_text_in_page']=False
 s['typographic_equivalence']={'version':'reviewed-line-wrap-spans/1',**pins}
 # The v5 report established that these exact positions/evidence came from
 # ECA. This operation reopens only the bounded PDF and small proof files.
 item={'id':s['item_id'],'source_id':s['source_id'],'uf':s['uf'],'code':s['code'],
       'text':proposal['proposed_text'],'positions':s['position'],'evidence':s['evidence']}
 if not reviewer(item,source,s):raise ValueError('vector proof rejected '+s['item_id'])
 passed+=1
out={'method':'Recheck PDF vector row boundaries and pinned v5 ECA sample evidence without reading ECA shards','actor_type':'automated','base_report_sha256':expected,'reviewer_sha256':digest(ROOT/'pipeline/progressive_typographic_equivalence.py'),'source_sha256':source['sha256'],'samples_passed':passed,'source_data_modified':False,'limitations':['The v5 report, not this bounded operation, established binding of item evidence and positions to the ECA snapshot.','Census completeness and end-to-end ingest are not established.','Adversarial widened-row control is a separate unit test.']}
path=HERE/'equivalence-vector-local-verification.json'
with path.open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'passed':passed,'sha256':digest(path),'output':str(path.relative_to(ROOT))}))
