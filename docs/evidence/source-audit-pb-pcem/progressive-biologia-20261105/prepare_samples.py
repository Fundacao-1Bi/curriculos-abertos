#!/usr/bin/env python3
"""Pin an explicitly stratified, source-verified PB Biology sample to the old RAW.

This does not rebind the old receipt to ECA, claim census completeness or alter
any publication. Source text and years are verified in the pinned primary PDF.
"""
import collections,gzip,hashlib,json,pathlib,re,sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import evidence_check,normalize,read_extraction_cache
D=pathlib.Path(__file__).resolve().parent
S='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
R='229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833'
C='6ccc3f20b4fc19f332a1e477d8038ae6625eee3273431c6067e8e732f5780a13'
receipt=ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json';pdf_path=ROOT/'data/raw/PB/pb-pcem.pdf';cache_path=ROOT/f'data/extracted/{S}-page-cell-v1.5.0.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for path,pin in [(receipt,R),(pdf_path,S),(cache_path,C)]:
 if sha(path)!=pin:raise ValueError('input hash mismatch')
m=json.loads(receipt.read_text()); source=next(s for s in m['sources'] if s['id']=='pb-pcem')
if source['sha256']!=S:raise ValueError('source mismatch')
cache=read_extraction_cache(cache_path)
if cache is None:raise ValueError('cache checksum invalid')
groups=collections.defaultdict(list); excluded='ca:pb-pcem:section:pb-pcem-fgbx-biologia-linha-025-obj-03'
for part in m['parts']:
 path=ROOT/part['path'];
 if sha(path)!=part['sha256'] or path.stat().st_size!=part['bytes']:raise ValueError('compressed shard mismatch')
 h=hashlib.sha256();count=size=0
 with gzip.open(path,'rb') as f:
  for line in f:
   h.update(line);count+=1;size+=len(line)
   if part['kind']!='items':continue
   item=json.loads(line); ev=item.get('evidence') or []; page=ev[0].get('page',0) if ev else 0
   if item.get('source_id')!='pb-pcem' or item.get('kind')!='objetivo_aprendizagem' or not 316<=page<=328 or item.get('id')==excluded:continue
   if re.search(r'\w-\s+\w',item.get('text','')):continue
   pos=[p for p in item.get('positions',[]) if p.get('stage')=='EM' and p.get('component')=='Biologia' and len(p.get('years') or [])==1]
   if len(pos)==1 and pos[0]['years'][0] in (1,2,3):groups[pos[0]['years'][0]].append(item)
 if h.hexdigest()!=part['decoded_sha256'] or count!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded shard mismatch')
chosen=[]
for year in (1,2,3):
 items=groups[year];items.sort(key=lambda i:(i['evidence'][0]['page'],i['evidence'][0]['bbox'][1],i['id']))
 if len(items)<2:raise ValueError('insufficient year candidates')
 multi=[i for i in items if len({e['page'] for e in i['evidence']})>1]
 if not multi:raise ValueError('cross-page stratum absent')
 for category,item in [('first',items[0]),('last',items[-1]),('cross_page',multi[0])]:
  if any(s['item_id']==item['id'] for s in chosen):raise ValueError('selection overlaps')
  pos=next(p for p in item['positions'] if p.get('component')=='Biologia' and p.get('years')==[year]);p=pos.get('position_evidence')
  if not isinstance(p,dict) or p.get('source_id')!='pb-pcem' or p.get('artifact_sha256')!=S:raise ValueError('position evidence identity missing')
  chosen.append({'item_id':item['id'],'source_id':'pb-pcem','uf':'PB','stage':'EM','component':'Biologia',
   'code':item.get('code'),'page':item['evidence'][0]['page'],'artifact_sha256':S,'text_sha256':hashlib.sha256(item['text'].encode()).hexdigest(),
   'text':item['text'],'position':item['positions'],'evidence':item['evidence'],'literal_text_in_page':True,
   'stratum':{'year':year,'risk':category},'actor_type':'automated','actor_id':'codex:pb_progress',
   'method':'predeclared first/last and first cross-page objective per printed year, excluding flagged textual hyphen and unresolved segmentation'})
with pymupdf.open(pdf_path) as pdf:
 for sample in chosen:
  item=next(i for i in groups[sample['stratum']['year']] if i['id']==sample['item_id'])
  if not evidence_check(item,cache,pdf):raise ValueError('literal evidence mismatch: '+item['id'])
  for e in item['evidence']:
   if e.get('source_id')!='pb-pcem' or e.get('artifact_sha256')!=S:raise ValueError('body source mismatch')
   clip=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']),sort=True)
   if normalize(e['excerpt']) not in normalize(clip):raise ValueError('body bbox mismatch '+item['id'])
  pos=next(p for p in item['positions'] if p.get('component')=='Biologia' and p.get('years')==[sample['stratum']['year']]);e=pos['position_evidence']
  clip=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']),sort=True)
  if normalize(e['excerpt']) not in normalize(clip):raise ValueError('position bbox mismatch '+item['id'])
  compact=re.sub(r'\s+','',e['excerpt']).casefold();year=sample['stratum']['year']
  if not re.match(rf'^{year}(?:ª|a\.)',compact):raise ValueError('printed year mismatch '+item['id'])
sidecar={'kind':'progressive-sample-sidecar-not-publication','publication':m['id'],'manifest_sha256':R,
 'source_id':'pb-pcem','artifact_sha256':S,'actor_type':'automated','method':'PDF-bound stratified sampling of Biology FGB, subject to independent visual review',
 'samples':chosen,'limits':['Historical RAW is pinned to ca-7d, not the ECA; a successor receipt and binding are required.',
 'Automated verification is not independent visual or human review, nor an independent census or UF approval.',
 'Unresolved paragraph segmentation at pp.317 and 322–323 remains outside this selected sample; no omitted or changed item is approved.',
 'Metadata and literal extraction must be revalidated against the actual candidate before reuse.']}
p=D/'biology-sample-sidecar.json'
with p.open('x') as f:json.dump(sidecar,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'samples':len(chosen),'strata':[x['stratum'] for x in chosen]}))
