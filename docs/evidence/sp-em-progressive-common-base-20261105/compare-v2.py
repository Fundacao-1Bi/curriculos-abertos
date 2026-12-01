#!/usr/bin/env python3
"""Compare independent SP EM PDF label census with immutable candidate; no mutation."""
import collections, gzip, hashlib, json, sys
from pathlib import Path
R=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(R/'pipeline'))
from progressive_delivery import _eligible_learning, _item_scopes
M=R/'data/bundles/common-base-20261105/snapshot.manifest.json'
C=R/'docs/evidence/source-audit-sp-whole/sp-em/sp-em-primary-census.json'
V=R/'docs/evidence/source-audit-sp-whole/sp-em/sp-em-independent-verification.json'
P=R/'data/raw/SP/sp-curriculo-em-isbn.pdf'
O=Path(__file__).with_name('comparison-v2.json')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
assert not O.exists()
assert sha(M)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
m=json.loads(M.read_text()); c=json.loads(C.read_text()); v=json.loads(V.read_text())
assert sha(P)==c['source_sha256']==v['artifact_sha256']
assert sha(C)==v['census_sha256'] and v['passed']
source='sp-curriculo-em-isbn'; items=[]
for part in m['parts']:
 if part['kind']!='items': continue
 path=R/part['path']; assert sha(path)==part['sha256']
 with gzip.open(path,'rt',encoding='utf-8') as f:
  for line in f:
   x=json.loads(line)
   if x.get('source_id')==source and _eligible_learning(x):items.append(x)
labels=collections.Counter((x['page'],x['code']) for x in c['labels'])
matched=collections.Counter(); unmatched=[]; no_code=[]; scopes=collections.Counter()
for item in items:
 code=item.get('code'); ev=item.get('evidence',[])
 for scope in _item_scopes(item): scopes[str(scope[2])]+=1
 if not code:
  no_code.append(item['id']); continue
 pages={e.get('page') for e in ev if e.get('source_id')==source and e.get('evidence_role')=='code_locator' and isinstance(e.get('page'),int)}
 hits=[(p,code) for p in pages if labels[(p,code)]]
 if len(hits)==1: matched[hits[0]]+=1
 else: unmatched.append({'id':item['id'],'code':code,'pages':sorted(pages),'matches':len(hits)})
missing=labels-matched; extra=matched-labels
report={'source_id':source,'candidate':m['id'],'manifest_sha256':sha(M),'pdf_sha256':sha(P),'census_sha256':sha(C),'historical_independent_verifier_sha256':sha(V),'eligible_source_items':len(items),'scope_counts':dict(scopes),'pdf_label_occurrences':sum(labels.values()),'matched_label_occurrences':sum((labels & matched).values()),'census_labels_without_eligible_match_count':sum(missing.values()),'candidate_match_excess_count':sum(extra.values()),'items_no_code_count':len(no_code),'unmatched_items_count':len(unmatched),'unmatched_items':unmatched,'label_missing_examples':[{'page':p,'code':code,'count':n} for (p,code),n in sorted(missing.items())][:40], 'limits':['A page/code match does not independently prove the correct component or complete canonical wording.','Historical census includes itinerary and non-core content; unmatched labels must be classified before use as a progressive denominator.','No sample has been reviewed or installed; this report is not a progressive scope census or acceptance.']}
O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in report.items() if k not in ('unmatched_items','label_missing_examples')},ensure_ascii=False))
