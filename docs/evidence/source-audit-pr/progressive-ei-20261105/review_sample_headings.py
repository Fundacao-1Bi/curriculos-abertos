#!/usr/bin/env python3
"""Review the printed headings on each selected PR sample page; no mutation of data."""
import hashlib,json,re,unicodedata
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[4]
PDF=ROOT/'data/raw/PR/pr-referencial-eief-2025.pdf'
DRAFT=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/binding-v2.json'
OUT=Path(__file__).with_name('sample-heading-review-v2.json')
ADAPTER=ROOT/'data/manifests/uncoded/pr-items.json'
DRAFT_SHA='82214c00d26f116315dbcf3210ea41e3d60999639027c2c574d71208a1fcc3dc'
ADAPTER_SHA='55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00'
PDF_SHA='ce72aefb003c006d41e0912bc0744eaf2fb6dfca941d6de716293b593a495f46'
EXPECTED_BASE='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def norm(s): return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',s).replace('\u00ad','')).strip().casefold()
def require(x,msg):
 if not x: raise ValueError(msg)
def bind_drafts(drafts,items):
 by_id={}
 for item in items:
  key=item.get('id');require(isinstance(key,str) and key not in by_id,'duplicate adapter id');by_id[key]=item
 require(len(drafts)==30 and len({s['item_id'] for s in drafts})==30,'draft count')
 for sample in drafts:
  item=by_id.get(sample['item_id']);require(isinstance(item,dict),'sample id not in adapter')
  require(item.get('source_id')==sample.get('source_id')=='pr-referencial-eief-2025','source mismatch')
  require(item.get('code')==sample.get('code') and item.get('page')==sample.get('page'),'code or page mismatch')
  require(item.get('positions')==sample.get('positions') and item.get('evidence')==sample.get('evidence'),'position or evidence mismatch')
  require(hashlib.sha256(item['text'].encode('utf8')).hexdigest()==sample.get('text_sha256'),'text mismatch')
  require(len(item['positions'])==1 and item['positions'][0].get('component')==sample['stratum']['component'] and item['positions'][0].get('age_group')==sample['stratum']['printed_age_group'],'stratum mismatch')
 return True

def review():
 require(sha(PDF)==PDF_SHA,'PDF identity');require(sha(DRAFT)==DRAFT_SHA,'draft hash');require(sha(ADAPTER)==ADAPTER_SHA,'adapter hash')
 data=json.loads(DRAFT.read_text());require(data['base_manifest_sha256']==EXPECTED_BASE and data['source_id']=='pr-referencial-eief-2025','draft identity')
 drafts=data['drafts'];bind_drafts(drafts,json.loads(ADAPTER.read_text()))
 doc=fitz.open(PDF);rows=[]
 for s in drafts:
  page=s['page'];require(type(page) is int and 1<=page<=len(doc),'page')
  p=doc[page-1]; age=s['stratum']['printed_age_group']; field=s['stratum']['component'];ev=s['evidence']
  require(len(ev)==1 and ev[0]['page']==page and ev[0]['source_id']==data['source_id'],'evidence')
  box=fitz.Rect(ev[0]['bbox']);require(not box.is_empty and p.rect.contains(box),'bbox')
  lines=[]
  for block in p.get_text('dict')['blocks']:
   for line in block.get('lines',[]):
    lines.append((' '.join(span['text'] for span in line['spans']),fitz.Rect(line['bbox'])))
  ages=[(t,b) for t,b in lines if 'organizador curricular' in norm(t) and norm(age) in norm(t)]
  fields=[(t,b) for t,b in lines if 'campo de experiência' in norm(t) and norm(field) in norm(t)]
  require(len(ages)==len(fields)==1,'headings absent or ambiguous '+s['item_id'])
  require(ages[0][1].y1 < fields[0][1].y0 and fields[0][1].y1 < box.y0,'headings not above evidence '+s['item_id'])
  require(norm(ev[0]['excerpt']) in norm(p.get_text(clip=box)),'excerpt outside bbox '+s['item_id'])
  rows.append({'item_id':s['item_id'],'page':page,'component':field,'printed_age_group':age,'age_heading':{'text':ages[0][0],'bbox':list(ages[0][1])},'field_heading':{'text':fields[0][0],'bbox':list(fields[0][1])},'sample_bbox':list(box),'method':'native-text-lines-and-page-geometry-v1','status':'automated_documentary_review_not_gate_approval'})
 require(len({(r['component'],r['printed_age_group']) for r in rows})==30,'strata')
 return {'schema':'pr-ei-sample-heading-review-v1','source_id':data['source_id'],'publication':data['publication'],'base_manifest_sha256':EXPECTED_BASE,'pdf_sha256':PDF_SHA,'draft_sha256':sha(DRAFT),'adapter_sha256':sha(ADAPTER),'method':'automated native PDF text and geometry, exact NFKC/case/whitespace heading match; field and age headings above sample bbox on same physical page','count':len(rows),'rows':rows,'limitations':['No independent visual or pedagogical review.','Does not attest full census, global uniqueness, relations, or integration into a successor.','Age labels preserve the printed annual groups and do not infer month bounds.','The sample text check is normalized rather than byte-literal.']}
if __name__=='__main__':
 result=review()
 with OUT.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 print(str(OUT),sha(OUT))
