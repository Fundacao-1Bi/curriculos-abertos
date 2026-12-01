#!/usr/bin/env python3
"""Prepare a bounded PB p.370 split candidate; no mutation of active inputs.

Independent peer review must adjudicate whether two sentences printed within one
paragraph are two learning objectives before integration.
"""
import copy, hashlib, json, pathlib, sys
ROOT=pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'pipeline'))
import pymupdf
from ingest import make_item, evidence_check, finalize_items, read_extraction_cache
from validate_artifact import validators

SOURCE_SHA='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
CACHE_SHA='6ccc3f20b4fc19f332a1e477d8038ae6625eee3273431c6067e8e732f5780a13'
ADAPTER_SHA='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'
PART_SHA='4a35b7b5516f18a45b4005a639b9bc3ecdf52618d187140d48d3063603d3bbc2'
KEY='pb-pcem-fgbx-quimica-linha-030-obj-04'
NEW_KEY='pb-pcem-fgbx-quimica-linha-030-obj-05'
SPLIT='enantiômeros. Identificar'
paths={'pdf':'data/raw/PB/pb-pcem.pdf','adapter':'data/manifests/uncoded/pb-pcem-items.json',
       'part':'data/manifests/uncoded/pb-pcem-part-fgb-exatas-humanas.json',
       'cache':f'data/extracted/{SOURCE_SHA}-page-cell-v1.5.0.json','manifest':'data/manifests/northeast.json'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
for name,pin in [('pdf',SOURCE_SHA),('adapter',ADAPTER_SHA),('part',PART_SHA),('cache',CACHE_SHA)]:
 if sha(ROOT/paths[name])!=pin:raise ValueError(f'{name} hash mismatch')
source=next(s for s in json.loads((ROOT/paths['manifest']).read_text()) if s.get('id')=='pb-pcem')
if source['sha256']!=SOURCE_SHA:raise ValueError('source identity mismatch')
adapter=json.loads((ROOT/paths['adapter']).read_text()); part=json.loads((ROOT/paths['part']).read_text())
items=adapter['items']; matches=[i for i in items if i.get('key')==KEY]
if len(matches)!=1 or any(i.get('key')==NEW_KEY for i in items):raise ValueError('target key collision')
original=matches[0]
if [i for i in part['items'] if i.get('key')==KEY]!=[original]:
 # Main adapter may add an ordering field absent from its partition.
 p=[i for i in part['items'] if i.get('key')==KEY]
 if len(p)!=1 or {k:v for k,v in original.items() if k!='source_order'}!=p[0]:raise ValueError('adapter and part disagree')
if original['text'].count(SPLIT)!=1:raise ValueError('source sentence boundary changed')
first,second=original['text'].split(' Identificar',1); second='Identificar'+second
fragments=[[(260.0,565.0,407.0,623.0),(260.0,627.0,318.0,638.0)],
           [(319.0,627.0,370.0,638.0),(260.0,643.0,390.0,701.0)]]
cache=read_extraction_cache(ROOT/paths['cache'])
if cache is None:raise ValueError('cache checksum invalid')
output=[];schema=validators(ROOT,'1.1.0')
with pymupdf.open(ROOT/paths['pdf']) as pdf:
 page=pdf[369]
 for index,(text,boxes) in enumerate(zip((first,second),fragments)):
  item=copy.deepcopy(original); key=KEY if index==0 else NEW_KEY
  item.update(key=key,text=text,locator='pb-pcem:'+key)
  item.pop('source_order',None)
  item['source_context']={**item['source_context'],'unit_rule':'candidate_split_at_complete_sentence_in_same_printed_paragraph',
      'split_review_status':'pending_independent_documentary_review','original_key':KEY}
  evidence=[]
  for j,box in enumerate(boxes):
   excerpt=' '.join(page.get_text('text',clip=pymupdf.Rect(box),sort=True).split())
   if not excerpt:raise ValueError('empty primary fragment')
   ev=copy.deepcopy(original['evidence'][0]);ev.update(excerpt=excerpt,bbox=list(box),locator=f'pb-pcem:{key}:fragment-{j+1}:p370')
   evidence.append(ev)
  item['evidence']=evidence
  built=make_item(source,None,text,370,'document-specific-uncoded-adapter',item['locator'],quality='literal_text_and_explicit_context_checked')
  built.update(kind=item['kind'],positions=item['positions'],document_specific_adapter=True,structural_key=key,
     id=f'ca:pb-pcem:section:{key}',parent_id=f'ca:pb-pcem:section:{item["parent_key"]}',evidence=copy.deepcopy(evidence),
     source_context=item['source_context'],publication_status='source_attributed')
  built.pop('position_unknown_reason',None)
  if not evidence_check(built,cache,pdf):raise ValueError(f'literal verification failed: {key}')
  final=finalize_items([built],[source])
  if len(final)!=1:raise ValueError('finalizer lost item')
  schema['Learning'].validate(final[0]);output.append(item)
if ' '.join(i['text'] for i in output)!=original['text']:
 raise ValueError('split does not preserve original text')
report={'status':'candidate_pending_independent_adjudication','source_id':'pb-pcem','page':370,'pdf_sha256':SOURCE_SHA,
 'adapter_sha256':ADAPTER_SHA,'part_sha256':PART_SHA,'cache_sha256':CACHE_SHA,'manifest_sha256':sha(ROOT/paths['manifest']),
 'original':original,'replacement':output[0],'addition':output[1],
 'checks':{'original_text_preserved':True,'literal_fragments_and_schema':True,'unique_new_key':True,'original_parent_and_positions_preserved':True},
 'limits':['The source prints both sentences in a single paragraph; distinct objective units require independent adjudication.',
           'No source adapter, extracted cache, source receipt, publication or pointer was modified.',
           'The source spelling cis-transnos, is preserved literally; no editorial correction has been inferred.',
           'Candidate IDs, parent links, samples and relations must be validated against the actual update base before integration.']}
p=pathlib.Path(__file__).with_name('delta-candidate.json')
with p.open('x') as f: json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'status':report['status']},ensure_ascii=False))
