#!/usr/bin/env python3
"""Propose two bounded line-wrap whitespace repairs, never mutate inputs.

The source's printed hyphen is preserved. Every edit is bound to two physically
adjacent lines, canonical source/adapter hashes and an exact preimage span.
Independent lexical and geometry review remains required.
"""
import hashlib,json,pathlib
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];D=pathlib.Path(__file__).resolve().parent
SOURCE='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8';ADAPTER='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'
pdf=ROOT/'data/raw/PB/pb-pcem.pdf';adapter=ROOT/'data/manifests/uncoded/pb-pcem-items.json'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
if sha(pdf)!=SOURCE or sha(adapter)!=ADAPTER:raise ValueError('source/adapter pin mismatch')
items=json.loads(adapter.read_text())['items']; by={i['key']:i for i in items}
if len(by)!=len(items):raise ValueError('duplicate adapter key')
cases=[('pb-pcem-fgbx-biologia-linha-036-obj-02','aplicá- los','aplicá-los','características hereditárias e aplicá-','los para interpretar o surgimento de'),
 ('pb-pcem-fgbx-biologia-linha-036-obj-04','pré- mendelianas','pré-mendelianas','identificar concepções pré-','mendelianas sobre a')]
changes=[]
with pymupdf.open(pdf) as doc:
 page=doc[324];lines=[]
 for block in page.get_text('dict')['blocks']:
  for line in block.get('lines',[]):
   x,y,x2,y2=line['bbox'];text=''.join(s['text'] for s in line['spans']).strip()
   if 246.5<x<248 and text:lines.append({'text':text,'bbox':[round(v,5) for v in line['bbox']]})
 lines.sort(key=lambda x:x['bbox'][1])
 for key,old,new,before,after in cases:
  item=by[key];text=item['text']
  if item.get('source_id')!='pb-pcem' or item.get('page')!=325 or text.count(old)!=1:raise ValueError('unexpected preimage')
  found=[i for i in range(len(lines)-1) if lines[i]['text']==before and lines[i+1]['text']==after]
  if len(found)!=1:raise ValueError('expected adjacent physical lines absent or ambiguous')
  idx=found[0];a,b=lines[idx],lines[idx+1]
  if not (a['text'].endswith(old.split(' ')[0]) and b['text'].startswith(old.split(' ')[1]) and 0<=b['bbox'][1]-a['bbox'][3]<4):raise ValueError('not a line-wrap whitespace')
  corrected=text.replace(old,new,1);offset=text.index(old)
  if corrected[:offset]!=text[:offset] or corrected[offset+len(new):]!=text[offset+len(old):]:raise ValueError('out-of-scope edit')
  changes.append({'key':key,'original_id':f'ca:pb-pcem:section:{key}','preimage':item,
   'text_before_sha256':hashlib.sha256(text.encode()).hexdigest(),'text_after':corrected,
   'text_after_sha256':hashlib.sha256(corrected.encode()).hexdigest(),
   'change':{'start':offset,'before':old,'after':new,'original_hyphen_retained':True,'spaces_removed':1},
   'line_before':a,'line_after':b})
report={'status':'candidate_pending_independent_review','source_id':'pb-pcem','artifact_sha256':SOURCE,'adapter_sha256':ADAPTER,
 'physical_page':325,'method':'native PDF line geometry and exact span replacement; preserve literal evidence and printed hyphen',
 'actor_type':'automated','actor_id':'codex:pb_progress','changes':changes,
 'limits':['Only these two occurrences are reviewed; other line breaks and hyphens remain unclassified.',
 'Original excerpts remain literal and unchanged; an explicit proof of text-evidence equivalence is required before ingestion.',
 'No active adapter, cache, receipt, bundle or publication changed. No human review claimed.',
 'No decision about p.317 or p.322 segmentation is made by these typographic edits.']}
p=D/'p325-hyphen-delta-candidate.json'
with p.open('x') as f:json.dump(report,f,indent=2,ensure_ascii=False);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'changes':len(changes),'status':report['status']}))
