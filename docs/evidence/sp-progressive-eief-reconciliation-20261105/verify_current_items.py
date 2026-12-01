#!/usr/bin/env python3
"""Single verified read of manifest item shards, restricted report to SP EI/EF."""
import collections, gzip, hashlib, json, sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'pipeline'))
from progressive_delivery import _eligible_learning, _item_scopes, _scope_key
P=R/'data/bundles/common-base-20261105/snapshot.manifest.json'
raw=P.read_bytes(); assert hashlib.sha256(raw).hexdigest()=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
m=json.loads(raw); receipt=R/'var/jobs/common-base-sp-refresh-20261105-r1/reconciliation/sp-curriculo-eief-isbn.json'; rc=json.loads(receipt.read_bytes())
side=R/'data/manifests/uncoded/sp-eief-structured-v4-items.json'; s=json.loads(side.read_bytes()); byid={'ca:sp-curriculo-eief-isbn:section:'+i['key']:i for i in s['items']}
gate=R/'docs/evidence/common-base-20261105/progressive-release-check.json'; gs=json.loads(gate.read_bytes())
scopes=[x for x in gs['scope_readiness'] if x['uf']=='SP' and x['stage'] in {'EI','EF'}];units=rc['document_inventory']['units']; expected={}
for scope in scopes:
 st,c=scope['stage'],scope['component']; part=st+' — '+c
 defs=next(u for u in units if u['part']==part and u['unit_id'].endswith(':definitions'))['item_checks']
 comps=[i for u in units if u['part']==part and u['unit_id'].endswith(':competencies') for i in u['item_checks'] if any(p.get('stage')==st and p.get('component')==c for p in byid[i['item_id']]['positions'])]
 expected[_scope_key(('SP',st,c))]={i['item_id'] for i in defs+comps}
actual=collections.defaultdict(set);target={};shards=[]
for part in m['parts']:
 if part['kind']!='items':continue
 p=R/part['path'];b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==part['sha256']; d=gzip.decompress(b);assert hashlib.sha256(d).hexdigest()==part['decoded_sha256']; lines=d.splitlines();assert len(lines)==part['records']
 shards.append({'path':part['path'],'sha256':part['sha256'],'records':len(lines)})
 for line in lines:
  # Fast source prefilter before JSON parsing; no other source enters this evidence.
  if b'sp-curriculo-eief-isbn' not in line:continue
  i=json.loads(line)
  if i.get('source_id')!='sp-curriculo-eief-isbn':continue
  if i.get('id','').endswith(('EIO2TS04','EIO3TS04')): target[i['id']]={'positions':i.get('positions'),'code':i.get('code'),'text_sha256':hashlib.sha256(i['text'].encode()).hexdigest()}
  if not _eligible_learning(i):continue
  for k in {_scope_key(s) for s in _item_scopes(i)}:
   if k in expected: actual[k].add(i['id'])
rows=[]
for scope in scopes:
 k=_scope_key(('SP',scope['stage'],scope['component']));a=actual[k];e=expected[k]
 rows.append({'stage':scope['stage'],'component':scope['component'],'receipt_sidecar_ids':len(e),'current_scope_ids':len(a),'gate_report_count':scope['item_count'],'receipt_ids_missing_from_current_scope':sorted(e-a),'current_scope_ids_not_in_receipt_selection':sorted(a-e)})
assert len(target)==2
report={'source_id':'sp-curriculo-eief-isbn','base_manifest_sha256':hashlib.sha256(raw).hexdigest(),'receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),'sidecar_sha256':hashlib.sha256(side.read_bytes()).hexdigest(),'gate_sha256':hashlib.sha256(gate.read_bytes()).hexdigest(),'shards_verified':shards,'scope_set_comparison':rows,'target_items':target,'limits':['Selection of expected IDs uses historical receipt and sidecar, not an independent new source census.','Checks data identity and scope set membership, not whether PDF text or position is semantically correct, sampling, eligibility of other source content, or progressive acceptance.','Only source sp-curriculo-eief-isbn and current EI/EF scopes are inspected.']}
out=Path(__file__).with_name('current-scope-set-verification.json')
with out.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'shards':len(shards),'scopes':len(rows),'unequal':sum(bool(r['receipt_ids_missing_from_current_scope'] or r['current_scope_ids_not_in_receipt_selection']) for r in rows),'targets':target},ensure_ascii=False))
