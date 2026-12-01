#!/usr/bin/env python3
"""Prepare a source-only PB split on paragraph boundary across pages 322/323.

Read-only with respect to all active inputs. This is a candidate; it is not an
update receipt, publication or approval. A separate peer review is mandatory.
"""
import copy,hashlib,json,pathlib,sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import make_item,evidence_check,finalize_items,read_extraction_cache
from validate_artifact import validators
S='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
A='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'
P='4a35b7b5516f18a45b4005a639b9bc3ecdf52618d187140d48d3063603d3bbc2'
C='6ccc3f20b4fc19f332a1e477d8038ae6625eee3273431c6067e8e732f5780a13'
paths={'pdf':'data/raw/PB/pb-pcem.pdf','adapter':'data/manifests/uncoded/pb-pcem-items.json',
 'part':'data/manifests/uncoded/pb-pcem-part-fgb-exatas-humanas.json','cache':f'data/extracted/{S}-page-cell-v1.5.0.json',
 'manifest':'data/manifests/northeast.json'}
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
for key,pin in [('pdf',S),('adapter',A),('part',P),('cache',C)]:
 if sha(ROOT/paths[key])!=pin:raise ValueError(f'{key} input pin mismatch')
source=next(s for s in json.loads((ROOT/paths['manifest']).read_text()) if s.get('id')=='pb-pcem')
if source['sha256']!=S:raise ValueError('source mismatch')
a=json.loads((ROOT/paths['adapter']).read_text());part=json.loads((ROOT/paths['part']).read_text())
key='pb-pcem-fgbx-biologia-linha-025-obj-03';newkey='pb-pcem-fgbx-biologia-linha-025-obj-04'
lookup={i['key']:i for i in a['items']};parts={i['key']:i for i in part['items']}
if len(lookup)!=len(a['items']) or len(parts)!=len(part['items']) or key not in lookup or newkey in lookup:raise ValueError('structural key mismatch/collision')
old=lookup[key]
if {k:v for k,v in old.items() if k!='source_order'}!=parts[key] or old['parent_key'] not in lookup:raise ValueError('original/part/parent mismatch')
boundary=' alimentar. relacionar '
if old['text'].count(boundary)!=1:raise ValueError('paragraph boundary mismatch')
first,second=old['text'].split(' relacionar ',1);second='relacionar '+second
specs=[(key,first,[(322,[247.0,673.0,382.0,720.0])]),
       (newkey,second,[(322,[247.0,732.0,382.0,744.0]),(323,[247.0,105.0,390.0,127.0])])]
cache=read_extraction_cache(ROOT/paths['cache'])
if cache is None:raise ValueError('cache checksum mismatch')
schema=validators(ROOT,'1.1.0');changes=[]
with pymupdf.open(ROOT/paths['pdf']) as pdf:
 for item_key,text,slices in specs:
  rec=copy.deepcopy(old);rec.update(key=item_key,text=text,locator='pb-pcem:'+item_key);rec.pop('source_order',None)
  rec['source_context']={**rec['source_context'],'unit_rule':'separate printed paragraphs; preserve page continuation',
    'split_origin_key':key,'split_review_status':'pending_independent_review'}
  rec['evidence']=[]
  for page,box in slices:
   excerpt=' '.join(pdf[page-1].get_text('text',clip=pymupdf.Rect(box),sort=True).split())
   ev=copy.deepcopy(next(e for e in old['evidence'] if e['page']==page))
   ev.update(bbox=box,excerpt=excerpt,locator=f'pb-pcem:{item_key}:p{page}')
   rec['evidence'].append(ev)
  built=make_item(source,None,text,322,'document-specific-uncoded-adapter',rec['locator'],quality='literal_text_and_explicit_context_checked')
  built.update(kind=rec['kind'],positions=rec['positions'],document_specific_adapter=True,structural_key=item_key,
   id=f'ca:pb-pcem:section:{item_key}',parent_id=f'ca:pb-pcem:section:{rec["parent_key"]}',
   evidence=copy.deepcopy(rec['evidence']),source_context=rec['source_context'],publication_status='source_attributed')
  built.pop('position_unknown_reason',None)
  if not evidence_check(built,cache,pdf):raise ValueError('literal failure: '+item_key)
  result=finalize_items([built],[source]);
  if len(result)!=1:raise ValueError('item lost at finalization')
  schema['Learning'].validate(result[0]);changes.append(rec)
if ' '.join(i['text'] for i in changes)!=old['text']:raise ValueError('original text not preserved')
report={'status':'candidate_pending_independent_review','source_id':'pb-pcem','source_sha256':S,'pages':[322,323],
 'adapter_sha256':A,'part_sha256':P,'cache_sha256':C,'manifest_sha256':sha(ROOT/paths['manifest']),
 'primary_census_sha256':sha(pathlib.Path(__file__).with_name('primary-paragraph-census.json')),
 'unit_rule':'Distinct printed paragraphs, even when the following paragraph starts lower-case; continuation is preserved across pages.',
 'replacement':{'key':key,'preimage':old,'value':changes[0]},'addition':{'key':newkey,'value':changes[1]},
 'checks':{'unique_new_key':True,'parent_present':True,'original_text_concatenation_preserved':True,
  'same_position_preserved':True,'literal_fragments':True,'learning_schema':True},
 'limits':['No active adapter, extracted cache, receipt, bundle, publication or pointer changed.',
 'Independent visual review of paragraph spacing, field, page continuation and placement still required.',
 'Final ID/relation/sample and source preservation checks must run against the actual update base before integration.',
 'The lowercase word relacionar is preserved as printed; no spelling or editorial correction is inferred.']}
p=pathlib.Path(__file__).with_name('p322-delta-candidate.json')
with p.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'status':report['status']}))
