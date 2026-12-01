import copy,hashlib,json,sys
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import verify_literal_attestation
sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
draw=(H/'position-delta-draft-v4.json').read_bytes();assert sha(draw)=='841eee86cb3d47ae2bad5b584421b7776790bcc9afb0824830eee7bf62b4b642';draft=json.loads(draw)
sm=(R/'docs/evidence/sp-ei-independent-scope-review-20261105/scope-v2-corrected-manifest.json').read_bytes();assert sha(sm)=='ffd5a23fedf5cbeca562d72fcf6ae99e91e201a0ca7550fb1b9c8f6e01286037';scopes={x['item_id']:x for x in json.loads(sm)['items']}
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==draft['source_sha256'];doc=fitz.open(pdf)
def render(page,box):
 pix=doc[page-1].get_pixmap(matrix=fitz.Matrix(2,2),clip=fitz.Rect(box),colorspace=fitz.csRGB,alpha=False,annots=False)
 return {'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':sha(pix.samples)}
source={'id':'sp-curriculo-eief-isbn','uf':'SP','sha256':draft['source_sha256'],'local_path':'data/raw/SP/sp-curriculo-eief-isbn.pdf'}
text_rows={x['item_id']:x for x in json.loads((H/'text-remediation-draft.json').read_bytes())['items']}
outdir=H/'position-attestations-corrected-v2';outdir.mkdir(exist_ok=False);results=[]
for row in draft['items']:
 if row['item_id'] not in text_rows:continue
 item=copy.deepcopy(row['preimage']['item']);item['positions']=row['proposed_positions'];item['text']=text_rows[item['id']]['proposed_text'];pos=item['positions'][0];scopepin=scopes[item['id']];scopepath=R/scopepin['path'];scopebytes=scopepath.read_bytes();assert sha(scopebytes)==scopepin['sha256'];scope=json.loads(scopebytes);assert sha(canon(item['positions']))==scope['positions_sha256']
 body=[e for e in item['evidence'] if e.get('evidence_role')!='code_locator'];assert len(body)==1
 page=body[0]['page'];box=list(doc[page-1].rect);sample={'item_id':item['id'],'source_id':source['id'],'uf':'SP','stage':'EI','component':pos['component'],'code':item['code'],'page':page,'artifact_sha256':source['sha256'],'literal_text_in_page':False,'text_sha256':sha(item['text'].encode())}
 anchors=[]
 for entry in scope['entries']:
  role=entry['role'];cand=item['evidence'] if role=='code' else pos['position_evidence'];matches=[e for e in cand if e['bbox']==entry['anchor_bbox']];assert len(matches)==1,(item['code'],role,len(matches));e=matches[0]
  anchors.append({'role':role,'value':entry['value'],'source_id':source['id'],'page':e['page'],'bbox':e['bbox'],'excerpt':e['excerpt'],'render':render(e['page'],e['bbox'])})
 review={'schema':'curriculos/literal-visual-attestation-v1','method':'independent-primary-region-visual-v1','verdict':'position_scope_match','reviewed_on':'2026-11-05','actor_id':'agent:sp-ei-position-attestation-producer','actor_type':'automated','bbox':box,'source_id':source['id'],'artifact_sha256':source['sha256'],'item_id':item['id'],'uf':'SP','code':item['code'],'text_sha256':sample['text_sha256'],'page':page,'stage':'EI','component':pos['component'],'positions_sha256':sha(canon(item['positions'])),'evidence_sha256':sha(canon(item['evidence'])),'render':render(page,box),'anchors':anchors,'scope_review':{'path':scopepin['path'],'sha256':scopepin['sha256']}}
 target=outdir/(item['code']+'.json');raw=canon(review)
 with target.open('xb') as f:f.write(raw)
 sample['position_attestation']={'path':str(target.relative_to(R)),'sha256':sha(raw)}
 valid=verify_literal_attestation(R,item,source,sample,position_only=True)
 bad=copy.deepcopy(item);bad['text']+=' changed';negative=not verify_literal_attestation(R,bad,source,sample,position_only=True)
 results.append({'item_id':item['id'],'sample_draft':sample,'preimage_sha256':row['preimage']['canonical_item_sha256'],'proposed_positions_sha256':sha(canon(item['positions'])),'accepted':valid,'negative_changed_text_rejected':negative})
report={'source_sha256':source['sha256'],'draft_sha256':sha(draw),'scope_manifest_sha256':sha(sm),'items':results,'status':'private_virtual_proofs_not_installed','limits':['Attestations bind independently reviewed scope to proposed positions, not current unmodified items.','No independent literal-text review or candidate installation is implied.']}
with (H/'position-attestations-corrected-report.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('accepted',sum(x['accepted'] for x in results),'negative',sum(x['negative_changed_text_rejected'] for x in results),'of',len(results))
