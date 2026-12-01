#!/usr/bin/env python3
"""Source-first provisional census of physical paragraph units in PB Biology FGB.

Count is derived exclusively from original PDF coordinates and visual paragraph
spacing. It is compared only afterward to pre-existing adapter records. This
is not an accepted learning census: source ambiguities require review.
"""
import collections,hashlib,json,pathlib,re,sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
from ingest import normalize
PDF=ROOT/'data/raw/PB/pb-pcem.pdf'; ADAPTER=ROOT/'data/manifests/uncoded/pb-pcem-items.json'
SOURCE_SHA='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
ADAPTER_SHA='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if sha(PDF)!=SOURCE_SHA or sha(ADAPTER)!=ADAPTER_SHA:raise ValueError('source/adapter pin mismatch')
units=[]
with pymupdf.open(PDF) as document:
 for page in range(316,329):
  lines=[]
  for block in document[page-1].get_text('dict')['blocks']:
   for line in block.get('lines',[]):
    x,y,x2,y2=line['bbox'];text=''.join(span['text'] for span in line['spans']).strip()
    # The objective column begins at x=247.25 in this document. Ignore the
    # preceding title/header and the next component after the last biology row.
    if 246.5<x<248 and 100<y<750 and (page!=316 or y>200) and (page!=328 or y<475) and text:
     lines.append({'text':text,'bbox':[round(q,5) for q in line['bbox']]})
  lines.sort(key=lambda l:(l['bbox'][1],l['bbox'][0])); groups=[]
  for line in lines:
   if not groups or line['bbox'][1]-groups[-1][-1]['bbox'][3]>6:groups.append([])
   groups[-1].append(line)
  # Preserve page continuations only on an unfinished preceding paragraph and
  # lower-case beginning of next page. Other cases remain subject to review.
  if units and groups and units[-1]['end_page']==page-1 and groups[0][0]['bbox'][1]<130 and not re.search(r'[.;:!?]$',units[-1]['text']) and groups[0][0]['text'][0].islower():
   group=groups.pop(0);units[-1]['text']+=' '+' '.join(x['text'] for x in group);units[-1]['end_page']=page
   units[-1]['fragments'].append({'page':page,'lines':group})
  for group in groups:
   units.append({'id':f'primary-p{page}-paragraph-{len(units)+1:03d}','start_page':page,'end_page':page,
    'text':' '.join(x['text'] for x in group),'fragments':[{'page':page,'lines':group}]})
for u in units:u['text_sha256']=hashlib.sha256(u['text'].encode()).hexdigest()
source_report={'actor_type':'automated','actor_id':'codex:pb_progress','source_id':'pb-pcem','artifact_sha256':SOURCE_SHA,
 'scope':'Formação Geral Básica, Biologia, objetivo de aprendizagem column, physical pages 316–328',
 'unit_rule':'One physically delimited printed paragraph in objective column, retaining continuations; not one sentence or one parser record.',
 'method':'PDF native line boxes; x=246.5..248pt; paragraph gap >6pt; page-continuation only for unterminated paragraph and lower-case start. Review all ambiguities; no extracted adapter used to define units.',
 'units':units,'count':len(units),'cross_page_count':sum(u['start_page']!=u['end_page'] for u in units),
 'limits':['Provisional source census by printed paragraphs; automated reading and heuristic boundaries require visual independent review.',
 'A printed paragraph may express multiple learning actions; neither source paragraph count nor adapter record count proves pedagogical equivalence.',
 'No source-wide coverage, current applicability, SourceWhole or beta acceptance is established.']}
source_path=pathlib.Path(__file__).with_name('primary-paragraph-census.json')
with source_path.open('x') as f:json.dump(source_report,f,indent=2,ensure_ascii=False);f.write('\n')
# Adapter is loaded only after the source-side census has been written.
adapter=json.loads(ADAPTER.read_text()); records=[i for i in adapter['items'] if i.get('kind')=='objetivo_aprendizagem'
 and any(p.get('component')=='Biologia' and p.get('stage')=='EM' for p in i.get('positions',[]) if isinstance(p,dict))
 and 316<=i.get('page',0)<=328]
by=collections.defaultdict(list)
for i in records:by[(i['page'],normalize(i['text']))].append(i)
def starts_in_box(unit,item):
 line=unit['fragments'][0]['lines'][0]['bbox']
 for e in item.get('evidence',[]):
  if e.get('page')!=unit['start_page'] or not isinstance(e.get('bbox'),list):continue
  b=e['bbox'];cx=(line[0]+line[2])/2;cy=(line[1]+line[3])/2
  if b[0]-1<=cx<=b[2]+1 and b[1]-1<=cy<=b[3]+1:return True
 return False
matches=[];unmatched=[];used=set();ambiguous=[]
for unit in units:
 candidates=[i for i in by[(unit['start_page'],normalize(unit['text']))] if starts_in_box(unit,i)]
 if len(candidates)==1:
  item=candidates[0];matches.append({'unit_id':unit['id'],'item_key':item['key'],'text_sha256':unit['text_sha256']});used.add(item['key'])
 elif len(candidates)>1:ambiguous.append({'unit_id':unit['id'],'item_keys':[i['key'] for i in candidates]})
 else:unmatched.append({'unit_id':unit['id'],'page':unit['start_page'],'end_page':unit['end_page'],'text':unit['text']})
extra=[{'item_key':i['key'],'page':i['page'],'text':i['text']} for i in records if i['key'] not in used]
report={'source_sha256':SOURCE_SHA,'adapter_sha256':ADAPTER_SHA,'primary_census_sha256':sha(source_path),
 'source_paragraph_count':len(units),'adapter_objective_count':len(records),'exact_unique_matches':len(matches),
 'unmatched_source_units':unmatched,'unmatched_adapter_items':extra,'ambiguous_matches':ambiguous,'matches':matches,
 'limits':['Unmatched units can reflect segmentation rather than missing text; equal counts do not establish reconciliation.',
 'This comparison does not validate references/relations, all source content or progressive delivery.']}
p=pathlib.Path(__file__).with_name('census-comparison.json')
with p.open('x') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'source_count':len(units),'adapter_count':len(records),'matches':len(matches),'source_unmatched':len(unmatched),'adapter_unmatched':len(extra),'ambiguous':len(ambiguous),'report_sha256':sha(p),'census_sha256':sha(source_path)}))
