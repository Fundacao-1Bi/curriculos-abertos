#!/usr/bin/env python3
"""Bind a pre-existing PR primary-document census to four immutable ECA shards.

Read only. Selection is one learning per printed field and age heading, using
smallest SHA256(item id); this is a draft, not source/UF acceptance.
"""
from pathlib import Path
from collections import Counter, defaultdict
import gzip, hashlib, json, sys, re, unicodedata
import fitz
ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
def normalized(s): return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s)).strip()
M='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PINS={M:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952','docs/evidence/source-audit-pr/pr-independent-denominator.json':'ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7','data/manifests/uncoded/pr-items.json':'55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00','data/raw/PR/pr-referencial-eief-2025.pdf':'ce72aefb003c006d41e0912bc0744eaf2fb6dfca941d6de716293b593a495f46'}
def sha(data):return hashlib.sha256(data).hexdigest()
def read(path):
 data=(ROOT/path).read_bytes();assert sha(data)==PINS[path],path;return data
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def main():
 manifest=json.loads(read(M)); census=json.loads(read('docs/evidence/source-audit-pr/pr-independent-denominator.json')); adapter=json.loads(read('data/manifests/uncoded/pr-items.json')); pdf=ROOT/'data/raw/PR/pr-referencial-eief-2025.pdf';read(str(pdf.relative_to(ROOT)))
 source='pr-referencial-eief-2025'; assert census['source_id']==source and census['artifact_sha256']==PINS[str(pdf.relative_to(ROOT))]
 entries=[e for e in census['expected_entries'] if e.get('header','').startswith('ORGANIZADOR CURRICULAR')]; assert len(entries)==len({e['id'] for e in entries})
 adapter_by={x['id']:x for x in adapter}; assert len(adapter_by)==len(adapter)
 records={}; details=[]
 for number in (39,40,41,42):
  part=next(p for p in manifest['parts'] if p['kind']=='items' and p['path'].endswith(f'items-{number:05}.jsonl.gz'))
  packed=(ROOT/part['path']).read_bytes(); assert len(packed)==part['bytes'] and sha(packed)==part['sha256']
  decoded=gzip.decompress(packed); lines=decoded.splitlines();assert len(decoded)==part['decoded_bytes'] and sha(decoded)==part['decoded_sha256'] and len(lines)==part['records']
  for line in lines:
   x=json.loads(line)
   if x.get('source_id')==source:
    assert x['id'] not in records;records[x['id']]=x
  details.append({'path':part['path'],'sha256':part['sha256'],'records':len(lines)})
 fields=('id','source_id','code','kind','text','positions','evidence')
 mismatches=[]; missing=[]; groups=defaultdict(list)
 for e in entries:
  a=adapter_by.get(e['id']); b=records.get(e['id'])
  if not a or not b:missing.append(e['id']);continue
  bad=[f for f in fields if canonical(a.get(f))!=canonical(b.get(f))]
  if bad:mismatches.append({'id':e['id'],'fields':bad,'adapter_evidence':a.get('evidence'),'eca_evidence':b.get('evidence')})
  pos=a.get('positions',[]);assert len(pos)==1 and pos[0]['stage']=='EI'
  assert any(ev.get('page')==e['page'] and ev.get('source_id')==source for ev in a['evidence'])
  groups[(pos[0]['component'],pos[0]['age_group'])].append((e,a,b))
 drafts=[]
 document=fitz.open(pdf)
 for (component,age),xs in sorted(groups.items()):
  e,a,b=min(xs,key=lambda t:sha(t[0]['id'].encode()))
  ev=a['evidence'][0]; page=document[ev['page']-1]
  if page.rotation:page.remove_rotation()
  clip=page.get_text('text',clip=fitz.Rect(ev['bbox'])+(-1,-1,1,1));ok=normalized(ev['excerpt']) in normalized(clip)
  drafts.append({'item_id':a['id'],'source_id':source,'code':a['code'],'page':e['page'],'text_sha256':sha(a['text'].encode()),'positions':a['positions'],'evidence':a['evidence'],'stratum':{'component':component,'printed_age_group':age},'automated_evidence_check_normalized':bool(ok),'acceptance':'draft_unbound_to_successor'})
 document.close()
 return {'source_id':source,'publication':manifest['id'],'base_manifest_sha256':PINS[M],'input_sha256':{k:v for k,v in PINS.items() if k!=M},'shards':details,'denominator_method':census['method'],'census_ei_entries':len(entries),'matched':len(entries)-len(missing),'missing_ids':missing,'mismatched_fields':mismatches,'strata_count':len(groups),'strata_counts':[{'component':k[0],'printed_age_group':k[1],'count':len(v)} for k,v in sorted(groups.items())],'sample_count':len(drafts),'sample_checks_passed':sum(x['automated_evidence_check_normalized'] for x in drafts),'drafts':drafts,'limits':['Only four item shards are checked; not a global duplicate audit.','Prior automated census and extraction retain their own provenance; independent whole-EI completeness has not been newly verified.','PDF clip text check is normalized, not exact byte literal nor independent visual position review.','A missing or changed record blocks incorporation; no source/UF or beta acceptance is asserted.']}
if __name__=='__main__':
 result=main(); out=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/binding-v2.json'
 with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 print(json.dumps({k:result[k] for k in ('census_ei_entries','matched','strata_count','sample_count','sample_checks_passed')},ensure_ascii=False)); print('missing',len(result['missing_ids']),'mismatches',len(result['mismatched_fields']))
