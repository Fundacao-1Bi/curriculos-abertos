#!/usr/bin/env python3
"""Review bounded primary PDF clips for the RR-EI draft; no gate or corpus edits."""
import hashlib,json,unicodedata
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
PDF=ROOT/'data/raw/RR/rr-dcr-ei-ef.pdf'; DRAFT=HERE/'ei-census-and-samples-draft-v4.json'
def sha(b): return hashlib.sha256(b).hexdigest()
assert sha(PDF.read_bytes())=='e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
assert sha(DRAFT.read_bytes())=='d0638a3f34a9ebe451853ed7102fa92f9eafe1bf89c1c06898e5fc82aef88885'
def normalize(s):return ' '.join(unicodedata.normalize('NFKC',s).split())
draft=json.loads(DRAFT.read_text()); results=[]
with fitz.open(PDF) as pdf:
 for sample in draft['sample_drafts']:
  clips=[]
  for role,e in ([('text',e) for e in sample['evidence']]+list(sample['positions'][0]['position_evidence'].items())):
   page=pdf[e['page']-1]; box=fitz.Rect(e['bbox']); assert box.is_valid and not box.is_empty and page.rect.contains(box)
   text=page.get_text('text',clip=box+(-1,-1,1,1),sort=True)
   assert normalize(e['excerpt']) in normalize(text),(sample['item_id'],role,e['page'])
   clips.append({'role':role,'page':e['page'],'bbox':e['bbox'],'excerpt_sha256':sha(e['excerpt'].encode()),'clip_text_sha256':sha(text.encode())})
  assert sample['code'] in ' '.join(e['excerpt'] for e in sample['evidence'])
  results.append({'item_id':sample['item_id'],'code':sample['code'],'clips':clips})
assert len(results)==17 and sum(len(i['clips']) for i in results)==52
out={'status':'automated_clipped_text_review_not_gate_binding','draft_sha256':sha(DRAFT.read_bytes()),'pdf_sha256':sha(PDF.read_bytes()),'method':'PyMuPDF native text from each bbox expanded 1pt; NFKC and whitespace normalization only; exact punctuation and accents retained','sample_count':len(results),'clip_count':sum(len(i['clips']) for i in results),'samples':results,'limits':['Not a human pedagogical review or full visual verification.','Clips check text presence, not that extracted scope interpretation is correct; age bounds and organizer linkage require separate documentary review.','Not a successor, source receipt, full-census audit, or ECA read.']}
p=HERE/'ei-sample-clip-audit-v2.json'
payload=json.dumps(out,ensure_ascii=False,indent=2)+'\n'
if p.exists():
 assert p.read_text()==payload,'existing immutable output differs'
else:
 with p.open('x') as f:f.write(payload)
print(sha(p.read_bytes()),p)
