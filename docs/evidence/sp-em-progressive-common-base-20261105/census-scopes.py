#!/usr/bin/env python3
"""Diagnostic census-to-candidate matching by original label geometry, without changing records."""
import collections,gzip,hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'pipeline'))
from progressive_delivery import _eligible_learning,_item_scopes
M=R/'data/bundles/common-base-20261105/snapshot.manifest.json';C=R/'docs/evidence/source-audit-sp-whole/sp-em/sp-em-primary-census.json';P=R/'data/raw/SP/sp-curriculo-em-isbn.pdf';O=Path(__file__).with_name('census-scopes.json')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
assert not O.exists() and sha(M)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55' and sha(C)=='c4c806d87847c17f97b71badb6a3d2300e1fe07e527cdafb7653f451cc1001ae'
m=json.loads(M.read_text());c=json.loads(C.read_text());assert sha(P)==c['source_sha256']
items=[]
for part in m['parts']:
 if part['kind']!='items':continue
 path=R/part['path'];assert sha(path)==part['sha256']
 with gzip.open(path,'rt',encoding='utf8') as f:
  for line in f:
   i=json.loads(line)
   if i.get('source_id')=='sp-curriculo-em-isbn' and _eligible_learning(i):items.append(i)
labels=c['labels']; idx=collections.defaultdict(list)
for ix,l in enumerate(labels):idx[(l['page'],l['code'])].append((ix,l))
matches=collections.defaultdict(list); unmatched=[]; uncoded=[]
for i in items:
 if not i.get('code'):
  uncoded.append({'id':i['id'],'kind':i.get('kind'),'scopes':[list(x) for x in sorted(_item_scopes(i),key=str)],'pages':sorted({e['page'] for e in i.get('evidence',[]) if type(e.get('page')) is int}),'structural_key':i.get('structural_key')});continue
 loc=[x for x in i.get('evidence',[]) if x.get('evidence_role')=='code_locator'];found=[]
 if len(loc)==1:
  ev=loc[0]; b=ev['bbox']
  for ix,l in idx[(ev['page'],i['code'])]:
   a=l['bbox'];x=(a[0]+a[2])/2;y=(a[1]+a[3])/2
   if b[0]-1<=x<=b[2]+1 and b[1]-1<=y<=b[3]+1:found.append((ix,l))
 if len(found)!=1:unmatched.append({'id':i['id'],'label_matches':len(found)});continue
 ix,l=found[0];matches[ix].append(i)
orggroups=collections.defaultdict(lambda:{'source_labels':0,'matched':0,'positions':collections.Counter(),'ids':[]})
for ix,l in enumerate(labels):
 org=[x for x in c['organizers'] if x['pages'][0]<=l['page']<=x['pages'][1]]
 key=(org[0]['section'] if len(org)==1 else 'outside_organizer',str(l['column']))
 g=orggroups[key];g['source_labels']+=1
 if len(matches[ix])==1:
  i=matches[ix][0];g['matched']+=1;g['ids'].append(i['id'])
  for scope in _item_scopes(i):g['positions'][str(scope[2])]+=1
out=[]
for (section,col),g in sorted(orggroups.items()):out.append({'section':section,'census_column':int(col),'source_label_occurrences':g['source_labels'],'candidate_matched_occurrences':g['matched'],'candidate_scope_counts':dict(g['positions']),'item_ids':sorted(g['ids'])})
report={'candidate':m['id'],'manifest_sha256':sha(M),'pdf_sha256':sha(P),'independent_census_sha256':sha(C),'source_id':'sp-curriculo-em-isbn','census_label_occurrences':len(labels),'unique_label_to_item_matches':sum(len(v)==1 for v in matches.values()),'unmatched_candidate_items':unmatched,'missing_label_count':sum(len(matches[i])==0 for i in range(len(labels))),'multiple_item_label_count':sum(len(matches[i])>1 for i in range(len(labels))),'sections':out,'uncoded_eligible':uncoded,'limits':['Sections and column membership derive from primary census and geometry; item scope counts are candidate claims and must not be inferred as independently verified position.','Independent printed labels include integrated itineraries and must be assessed against the core policy; this is not a progressive source-scope census.','Uncoded learning eligibility requires independent source inventory reconciliation, including grouping and classification.','No samples reviewed or attached and no candidate modified.']}
O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'labels':len(labels),'matched':report['unique_label_to_item_matches'],'unmatched':len(unmatched),'uncoded':len(uncoded),'groups':len(out)}))
