#!/usr/bin/env python3
import gzip,json,hashlib,difflib
from pathlib import Path
R=Path(__file__).resolve().parents[3]; M=R/'data/bundles/common-base-20261105/snapshot.manifest.json';O=Path(__file__).with_name('cnt-competencies.json')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
assert not O.exists() and sha(M)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55';m=json.loads(M.read_text());items=[]
for p in m['parts']:
 if p['kind']!='items':continue
 path=R/p['path'];assert sha(path)==p['sha256']
 with gzip.open(path,'rt') as f:
  for line in f:
   x=json.loads(line);key=x.get('structural_key') or ''
   if x.get('source_id')=='sp-curriculo-em-isbn' and (key.startswith('sp-em-natureza-list:number:') or key.startswith('sp-em-organizer:CNT:')):items.append(x)
a=[x for x in items if x['structural_key'].startswith('sp-em-natureza-list:number:')];b=[x for x in items if x['structural_key'].startswith('sp-em-organizer:CNT:')]; assert len(a)==len(b)==3
pairs=[]; used=set()
for x in sorted(a,key=lambda x:x['structural_key']):
 ys=sorted(((difflib.SequenceMatcher(None,x['text'],y['text'],autojunk=False).ratio(),y) for y in b),key=lambda t:t[0],reverse=True);score,y=ys[0];assert score>0.99 and y['id'] not in used;used.add(y['id'])
 sm=difflib.SequenceMatcher(None,x['text'],y['text'],autojunk=False);edits=[{'list':x['text'][i:j],'organizer':y['text'][k:l]} for op,i,j,k,l in sm.get_opcodes() if op!='equal']
 pairs.append({'list_id':x['id'],'list_pages':sorted({e['page'] for e in x['evidence']}),'list_text_sha256':hashlib.sha256(x['text'].encode()).hexdigest(),'organizer_id':y['id'],'organizer_pages':sorted({e['page'] for e in y['evidence']}),'organizer_text_sha256':hashlib.sha256(y['text'].encode()).hexdigest(),'exact_text_equal':x['text']==y['text'],'similarity':round(score,6),'text_edits':edits})
report={'candidate':m['id'],'manifest_sha256':sha(M),'pairs':pairs,'limits':['Text comparison is evidence of candidate payload similarity, not proof of semantic equivalence or error.','The printed occurrences are in different source locations; do not delete either record or collapse source references.','The difference is not resolved against the original PDF by this comparison.']};O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps(pairs,ensure_ascii=False))
