import hashlib,json
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent
sha=lambda b:hashlib.sha256(b).hexdigest()
a=(H/'position-delta-draft.json').read_bytes();assert sha(a)=='fac7cd47f2b4f7fb30a4b837336fec58924f7ce067bac1e87fbf421c2ed2ccfe'; pre=(H/'current-preimages.json').read_bytes();p=json.loads(pre); d=json.loads(a)
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==d['source_sha256'];doc=fitz.open(pdf)
stage=[]
for page in [47,49,51,53]:
 spans=[s for b in doc[page-1].get_text('dict')['blocks'] for l in b.get('lines',[]) for s in l['spans'] if s['text'] in ('E D U C A Ç Ã O','I N F A N T I L')];assert len(spans)==2
 stage.append({'page':page,'excerpt':'E D U C A Ç Ã O / I N F A N T I L','spans':[{'text':s['text'],'bbox':s['bbox']} for s in spans],'interpretation':'running page label; independent visual review required'})
page45=doc[44]; phrase='Campos de Experiências'; boxes=page45.search_for(phrase);assert len(boxes)==1
area={'page':45,'excerpt':phrase,'bbox':list(boxes[0]),'page_text_sha256':sha(page45.get_text().encode()),'interpretation':'curricular organization in EI introductory text; not an area label printed in each table'}
for item in d['items']:
 preimage=p['preimages'][item['item_id']];assert preimage['item']['positions']==item['current_positions'];item['preimage']=preimage;item['stage_evidence_candidates']=stage;item['area_evidence_candidate']=area
 item['limitations'].append('Etapa e organização são âncoras em outras páginas ou rótulos de margem: provas não satisfazem automaticamente o contrato genérico de mesma página nem revisão de abrangência.')
d['preimages_sha256']=sha(pre);d['previous_draft_sha256']=sha(a);d['status']='draft_uninstalled_pending_independent_review';d['method']+='; append authenticated full item preimages and native evidence for EI and field organization'
with (H/'position-delta-draft-v2.json').open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
print('15 full preimages, 4 running labels, field-organization p45; no scope attestation')
