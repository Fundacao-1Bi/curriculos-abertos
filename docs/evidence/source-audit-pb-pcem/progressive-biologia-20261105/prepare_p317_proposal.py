#!/usr/bin/env python3
"""Document a segmentation ambiguity, never mutate or authorize removal of IDs."""
import copy,gzip,hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[4]; D=pathlib.Path(__file__).resolve().parent
SOURCE='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
ADAPTER='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'
RECEIPT='229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833'
paths={'pdf':ROOT/'data/raw/PB/pb-pcem.pdf','adapter':ROOT/'data/manifests/uncoded/pb-pcem-items.json',
 'receipt':ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json','census':D/'primary-paragraph-census.json'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for k,pin in [('pdf',SOURCE),('adapter',ADAPTER),('receipt',RECEIPT)]:
 if sha(paths[k])!=pin:raise ValueError(k+' pin mismatch')
a=json.loads(paths['adapter'].read_text()); records={v['key']:v for v in a['items']}
k1='pb-pcem-fgbx-biologia-linha-005-obj-04';k2='pb-pcem-fgbx-biologia-linha-005-obj-05';first,second=records[k1],records[k2]
if any(first.get(k)!=second.get(k) for k in ('source_id','artifact_sha256','parent_key','positions','kind','page')):raise ValueError('scope/parent mismatch')
units=json.loads(paths['census'].read_text())['units'];matches=[u for u in units if u['start_page']==317 and u['text']==first['text']+' '+second['text']]
if len(matches)!=1:raise ValueError('source-first paragraph mismatch')
m=json.loads(paths['receipt'].read_text());ids={f'ca:pb-pcem:section:{k1}',f'ca:pb-pcem:section:{k2}'}
samples=[s for s in m['verification']['samples'] if s.get('item_id') in ids];relations=[]
for part in m['parts']:
 if part['kind']!='relations':continue
 path=ROOT/part['path']
 if sha(path)!=part['sha256']:raise ValueError('relation shard mismatch')
 decoded=hashlib.sha256();n=size=0
 with gzip.open(path,'rb') as f:
  for line in f:
   decoded.update(line);n+=1;size+=len(line);r=json.loads(line)
   if any(q.get('item_id') in ids for q in r.get('members',[])):relations.append(r.get('id'))
 if decoded.hexdigest()!=part['decoded_sha256'] or n!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded relation mismatch')
# This is deliberately NOT an ingestible replacement. It identifies the
# migration obligation if a uniform source-paragraph rule is ever adopted.
proposal={'status':'editorial_decision_pending_not_ingestible','source_id':'pb-pcem','source_sha256':SOURCE,'page':317,
 'adapter_sha256':ADAPTER,'receipt_sha256':RECEIPT,'primary_census_sha256':sha(paths['census']),
 'printed_paragraph':matches[0], 'existing_records':[first,second],
 'alternatives':[
  {'choice':'retain_two_existing_objective_ids','meaning':'Preserve two complete learning actions; paragraph census unit is distinct from canonical objective units.'},
  {'choice':'combine_into_one_paragraph_unit','meaning':'Would require explicit approved editorial rule, ID migration, preservation of references and a validated successor; no deletion authorized.',
   'hypothetical_text':first['text']+' '+second['text'],'candidate_surviving_key':k1,'historical_key_requiring_migration':k2}],
 'receipt_only_reference_check':{'scope':'PB historical source receipt only; not ECA transaction or external references',
  'sample_count':len(samples),'relation_ids':relations},
 'limits':['No choice is made, no ID or source record is altered or deleted.',
  'The original has two complete sentences within one printed paragraph; independent visual review is required.',
  'Changing segmentation requires source-wide rule and explicit migration proof; equal counts do not prove completeness.']}
p=D/'p317-segmentation-proposal.json'
with p.open('x') as f:json.dump(proposal,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'status':proposal['status'],'historical_samples':len(samples),'historical_relations':len(relations)}))
