#!/usr/bin/env python3
"""Check seven rotated SP year labels after recorded visual agent review."""
import hashlib,json,re
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
report=json.loads((HERE/'sample-report.json').read_text())
index=json.loads((HERE/'visual-index.json').read_text())
PDF=ROOT/'data/raw/SP/sp-curriculo-eief-isbn.pdf'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(PDF)==report['artifact_sha256']==index['source_sha256']
# Values recorded from the seven displayed crops. The verification reproduces
# text/identity bindings, but visual judgment itself is an automated-agent review.
expected={88:('EF12LP19','1º E 2º',[1,2]),89:('EF12LP06A','1º E 2º',[1,2]),103:('EF35LP01','3º, 4º, 5º',[3,4,5]),124:('EF69LP43B','6º ao 9º',[6,7,8,9]),118:('EF69LP13','6º ao 9º',[6,7,8,9]),139:('EF89LP27B','8º, 9º',[8,9]),135:('EF89LP05','8º, 9º',[8,9])}
rows=[]
with pymupdf.open(PDF) as pdf:
 for sample in report['samples']:
  if sample['position_evidence_literal_check']:continue
  page=sample['page']; code,label,years=expected[page]; position=sample['position'][0]; ev=position['position_evidence'][0]
  img=next(i for i in index['images'] if i['item_id']==sample['item_id'])
  assert sha(HERE/img['file'])==img['sha256'] and sample['code']==code and position['years']==years and ev['excerpt']==label
  raw=pdf[page-1].get_text('text',clip=pymupdf.Rect(ev['bbox']))
  assert ' '.join(raw.split())==' '.join(label.split())
  rows.append({'item_id':sample['item_id'],'code':code,'page':page,'year_label':label,'years':years,'bbox':ev['bbox'],'clip_text':raw.strip(),'image':img['file'],'image_sha256':img['sha256'],'position_literal_check':True,'visual_check':'The rendered row shows the rotated year label adjacent to this code; reviewed by automated agent, not a human.'})
assert len(rows)==7
output={'source_sha256':sha(PDF),'manifest_sha256':report['manifest_sha256'],'sample_report_sha256':sha(HERE/'sample-report.json'),'actor_type':'automated','method':'primary PDF native text clipped to year cell plus direct inspection of rendered crops','samples':rows,'limits':['The earlier generic evidence checker still reports seven failures on rotated cells; this supplemental check is not installed in the gate.','This reviews year label and adjacency in selected rows only; it does not review the whole table or prove a complete census.']}
p=HERE/'vertical-position-review.json'
with p.open('x') as f:json.dump(output,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'checked':len(rows),'failed':0,'output_sha256':sha(p)}))
