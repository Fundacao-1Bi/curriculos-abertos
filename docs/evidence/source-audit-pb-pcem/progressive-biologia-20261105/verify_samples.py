#!/usr/bin/env python3
"""Verify nine peer-reviewed PB Biology samples and test mutations; no writes to data."""
import copy,gzip,hashlib,json,pathlib,re,sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import evidence_check,normalize,read_extraction_cache
D=pathlib.Path(__file__).resolve().parent
S='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8';R='229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833';C='6ccc3f20b4fc19f332a1e477d8038ae6625eee3273431c6067e8e732f5780a13';SC='0eb250dc466f4e0ba3d514b9c30c13107f7a7cf945661110fdceed4514cebf41';PR='7a8d52c7f7b27be58642d07f3008fcd7255b043033375670fbb650550e193cfa'
paths={'pdf':ROOT/'data/raw/PB/pb-pcem.pdf','receipt':ROOT/'data/bundles/ca-ce95aa72db0a5084067e.manifest.json',
 'cache':ROOT/f'data/extracted/{S}-page-cell-v1.5.0.json','sidecar':D/'biology-sample-sidecar.json',
 'peer':ROOT/'var/jobs/pb-biology-sample-peer-20261105/peer-review.json'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for k,pin in [('pdf',S),('receipt',R),('cache',C),('sidecar',SC),('peer',PR)]:
 if sha(paths[k])!=pin:raise ValueError('input pin mismatch '+k)
m=json.loads(paths['receipt'].read_text());sc=json.loads(paths['sidecar'].read_text());peer=json.loads(paths['peer'].read_text());cache=read_extraction_cache(paths['cache'])
if not cache or peer.get('status')!='pass_with_limits' or peer.get('sample_sidecar_sha256')!=SC or peer.get('source_sha256')!=S or peer.get('receipt_manifest_sha256')!=R:raise ValueError('peer or cache not bound')
items={}; collection={k:hashlib.sha256() for k in ('items','relations')}
for part in m['parts']:
 p=ROOT/part['path'];h=hashlib.sha256();count=size=0
 if not p.resolve().is_relative_to(ROOT/'data/bundles') or sha(p)!=part['sha256'] or p.stat().st_size!=part['bytes']:raise ValueError('shard integrity mismatch')
 with gzip.open(p,'rb') as f:
  for line in f:
   h.update(line);collection[part['kind']].update(line);count+=1;size+=len(line)
   if part['kind']=='items':
    item=json.loads(line)
    if item.get('source_id')=='pb-pcem':
     if item['id'] in items:raise ValueError('duplicate id')
     items[item['id']]=item
 if h.hexdigest()!=part['decoded_sha256'] or count!=part['records'] or size!=part['decoded_bytes']:raise ValueError('decoded shard mismatch')
for k in collection:
 if collection[k].hexdigest()!=m['content_identity'][f'{k}_jsonl_sha256']:raise ValueError('collection mismatch')
reviewed={x['item_id']:x for x in peer['samples']}

def verify(sidecar):
 try:
  if (sidecar.get('kind')!='progressive-sample-sidecar-not-publication' or sidecar.get('publication')!=m['id']
      or sidecar.get('manifest_sha256')!=R or sidecar.get('source_id')!='pb-pcem' or sidecar.get('artifact_sha256')!=S):return False
  samples=sidecar['samples']; expected={(y,r) for y in (1,2,3) for r in ('first','last','cross_page')}
  if len(samples)!=9 or len({s['item_id'] for s in samples})!=9 or {(s['stratum']['year'],s['stratum']['risk']) for s in samples}!=expected:return False
  with pymupdf.open(paths['pdf']) as pdf:
   for s in samples:
    i=items[s['item_id']];r=reviewed[s['item_id']];year=s['stratum']['year']
    if (s.get('source_id')!='pb-pcem' or s.get('uf')!='PB' or s.get('stage')!='EM' or s.get('component')!='Biologia'
      or s.get('artifact_sha256')!=S or s.get('code')!=i.get('code') or s.get('text')!=i.get('text')
      or s.get('text_sha256')!=hashlib.sha256(i['text'].encode()).hexdigest()
      or s.get('position')!=i['positions'] or s.get('evidence')!=i['evidence'] or s.get('page')!=i['evidence'][0]['page']
      or s.get('literal_text_in_page') is not True or r.get('text_sha256')!=s['text_sha256'] or r.get('year')!=year
      or r.get('risk')!=s['stratum']['risk'] or r.get('bound_to_raw') is not True or r.get('fragments_and_continuity_passed') is not True):return False
    if not evidence_check(i,cache,pdf):return False
    for e in i['evidence']:
     if e.get('source_id')!='pb-pcem' or e.get('artifact_sha256')!=S:return False
     clipped=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']),sort=True)
     if normalize(e['excerpt']) not in normalize(clipped):return False
    positions=[p for p in i['positions'] if p.get('stage')=='EM' and p.get('component')=='Biologia' and p.get('years')==[year]]
    if len(positions)!=1:return False
    e=positions[0]['position_evidence']; clipped=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']),sort=True)
    if e.get('source_id')!='pb-pcem' or e.get('artifact_sha256')!=S or normalize(e['excerpt']) not in normalize(clipped):return False
    if not re.match(rf'^{year}(?:ª|a\.)',re.sub(r'\s+','',e['excerpt']).casefold()):return False
    if s['stratum']['risk']=='cross_page' and len({e['page'] for e in i['evidence']})<2:return False
  return True
 except Exception:return False
if not verify(sc):raise ValueError('positive sample verification failed')
controls=[]
def test(name,mutation):
 v=copy.deepcopy(sc);mutation(v);rejected=not verify(v);controls.append({'name':name,'rejected':rejected})
 if not rejected:raise ValueError('mutation accepted '+name)
test('wrong_manifest',lambda v:v.update(manifest_sha256='0'*64))
test('wrong_source',lambda v:v['samples'][0].update(source_id='other'))
test('wrong_code',lambda v:v['samples'][0].update(code='FICTICIO'))
test('wrong_text',lambda v:v['samples'][0].update(text='texto alterado'))
test('wrong_text_hash',lambda v:v['samples'][0].update(text_sha256='0'*64))
test('wrong_position',lambda v:v['samples'][0]['position'][0].update(years=[3]))
test('wrong_page',lambda v:v['samples'][0].update(page=1))
test('wrong_bbox',lambda v:v['samples'][0]['evidence'][0].update(bbox=[0,0,1,1]))
test('missing_continuation',lambda v:v['samples'][2].update(evidence=v['samples'][2]['evidence'][:1]))
test('false_literal',lambda v:v['samples'][0].update(literal_text_in_page=False))
report={'status':'passed_with_limits','source_id':'pb-pcem','source_sha256':S,'receipt_sha256':R,'sidecar_sha256':SC,
 'peer_report_path':str(paths['peer'].relative_to(ROOT)),'peer_report_sha256':PR,'samples':9,'negative_controls':controls,
 'limits':['The samples are pinned only to the historical RAW receipt, not ECA or any future successor.',
 'Automated sample and visual peer review do not establish the entire source census, equivalence, SourceWhole or beta.',
 'The two p325 typographic corrections and p322 segmentation are outside these samples and require separate integration.']}
p=D/'biology-sample-verification.json'
with p.open('x') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'samples':len(sc['samples']),'negative_controls':len(controls),'passed':True}))
