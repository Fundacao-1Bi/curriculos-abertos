#!/usr/bin/env python3
"""Verify two reviewed PB line-wrap whitespace repairs, without mutating data."""
import copy,hashlib,json,pathlib,re,sys
import pymupdf
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
D=pathlib.Path(__file__).resolve().parent
SOURCE='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8';ADAPTER='c80a391d15199fbe0a713c53e847dd26b07dcb07e7432715eef6d9a889348557'
DELTA='6192aa0a10b5c8d9b883a0e9e3f4d4047d00f2842d4e9f1ce965e243e58b7ab6';PEER='cd6fdd16314348e7e89fad2e0e85d3a6df6822d15dd94ad61851f970650c7b79'
pdfpath=ROOT/'data/raw/PB/pb-pcem.pdf';apath=ROOT/'data/manifests/uncoded/pb-pcem-items.json';dp=D/'p325-hyphen-delta-candidate.json';pp=ROOT/'var/jobs/pb-pcem-biology-peer-20261105/p325-hyphen-peer-review.json'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
for path,pin in [(pdfpath,SOURCE),(apath,ADAPTER),(dp,DELTA),(pp,PEER)]:
 if sha(path)!=pin:raise ValueError('input pin mismatch')
records=json.loads(apath.read_text())['items'];by={i['key']:i for i in records}
if len(by)!=len(records):raise ValueError('duplicate keys')
expected={'pb-pcem-fgbx-biologia-linha-036-obj-02':('aplicá- los','aplicá-los'),
          'pb-pcem-fgbx-biologia-linha-036-obj-04':('pré- mendelianas','pré-mendelianas')}
candidate=json.loads(dp.read_text())
with pymupdf.open(pdfpath) as pdf:
 lines=[]
 for block in pdf[324].get_text('dict')['blocks']:
  for line in block.get('lines',[]):
   x,y,x2,y2=line['bbox'];text=''.join(v['text'] for v in line['spans']).strip()
   if 246.5<x<248 and text:lines.append({'text':text,'bbox':[round(n,5) for n in line['bbox']]})
lines.sort(key=lambda l:l['bbox'][1])
def verify(value):
 try:
  if value.get('source_id')!='pb-pcem' or value.get('artifact_sha256')!=SOURCE or value.get('adapter_sha256')!=ADAPTER or value.get('physical_page')!=325:return False
  changes=value['changes'];
  if len(changes)!=len(expected) or {c['key'] for c in changes}!=set(expected):return False
  for change in changes:
   key=change['key'];original=by[key];before,after=expected[key];op=change['change'];text=original['text'];offset=text.index(before)
   if change['preimage']!=original or text.count(before)!=1 or op!={'start':offset,'before':before,'after':after,'original_hyphen_retained':True,'spaces_removed':1}:return False
   revised=text[:offset]+after+text[offset+len(before):]
   if change['text_after']!=revised or change['text_before_sha256']!=hashlib.sha256(text.encode()).hexdigest() or change['text_after_sha256']!=hashlib.sha256(revised.encode()).hexdigest():return False
   a,b=change['line_before'],change['line_after'];positions=[i for i in range(len(lines)-1) if lines[i]==a and lines[i+1]==b]
   if len(positions)!=1 or not a['text'].endswith(before.split(' ')[0]) or not b['text'].startswith(before.split(' ')[1]):return False
   if not 0<=b['bbox'][1]-a['bbox'][3]<4:return False
  return True
 except Exception:return False
if not verify(candidate):raise ValueError('valid candidate rejected')
controls=[]
def test(name,mutation):
 v=copy.deepcopy(candidate);mutation(v);rejected=not verify(v);controls.append({'name':name,'rejected':rejected})
 if not rejected:raise ValueError('accepted mutation: '+name)
test('source_hash',lambda v:v.update(artifact_sha256='0'*64))
test('original_text',lambda v:v['changes'][0]['preimage'].update(text='altered'))
test('wrong_key',lambda v:v['changes'][0].update(key='wrong'))
test('delete_printed_hyphen',lambda v:v['changes'][0]['change'].update(after='aplicálos'))
test('wrong_offset',lambda v:v['changes'][0]['change'].update(start=0))
test('wrong_bbox',lambda v:v['changes'][0]['line_before'].update(bbox=[0,0,1,1]))
test('wrong_line',lambda v:v['changes'][0]['line_after'].update(text='los outro'))
test('modified_outside_span',lambda v:v['changes'][0].update(text_after=v['changes'][0]['text_after']+' falso'))
report={'source_id':'pb-pcem','artifact_sha256':SOURCE,'adapter_sha256':ADAPTER,'delta_sha256':DELTA,
 'peer_report_path':str(pp.relative_to(ROOT)),'peer_report_sha256':PEER,'candidate_passed':True,'negative_controls':controls,
 'limits':['Only two reviewed whitespace edits; no global hyphenation rule is applied.',
 'Literal excerpts remain unchanged; the current ingestion verifier requires an explicit text-evidence equivalence mechanism before use.',
 'No data/receipt/publication was changed and no human review or national acceptance is claimed.']}
p=D/'p325-hyphen-verification.json'
with p.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'negative_controls':len(controls),'passed':True}))
