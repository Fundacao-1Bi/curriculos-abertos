import hashlib,json,sys
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import _phrase_in
sha=lambda b:hashlib.sha256(b).hexdigest()
b=(H/'position-delta-draft-v2.json').read_bytes();assert sha(b)=='6006cc8c575d55bd4ef124c439d25b0a41fc81fa523b97217a42bb8814862cad';d=json.loads(b)
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==d['source_sha256'];doc=fitz.open(pdf);p=doc[44]
def anchor(term):
 boxes=p.search_for(term);assert len(boxes)==1;rect=boxes[0];text=p.get_text('text',clip=rect);assert _phrase_in(term,text)
 return {'source_id':'sp-curriculo-eief-isbn','page':45,'bbox':list(rect),'excerpt':term,'method':'pymupdf-native-text-clip-v1','section':'Organização dos campos de experiências na Educação Infantil'}
stage=anchor('Educação Infantil');area=anchor('Campos de Experiências')
for item in d['items']:
 old=item['preimage']['item']['positions']; assert len(old)==1
 proposed=json.loads(json.dumps(old));proposed[0]['position_evidence']=[stage,area]+item['proposed_position_evidence']
 item['proposed_positions']=proposed
 item['anchor_checks']={'stage_native_literal':True,'area_native_literal':True,'component_excerpt_matches_gate_phrase':_phrase_in(proposed[0]['component'],item['proposed_position_evidence'][0]['excerpt']),'age_excerpt_matches_gate_phrase':_phrase_in(proposed[0]['age_group'],item['proposed_position_evidence'][1]['excerpt'])}
 item['limitations'].append('As novas âncoras EI e área são nativas e literais, mas p.45 não é página da célula; não satisfazem a regra genérica de mesma página e não provam abrangência. Componente e faixa também devem passar no contrato de frase ou prova alternativa válida.')
d['previous_draft_v2_sha256']=sha(b);d['status']='draft_uninstalled_pending_independent_review';d['method']+='; add literal native stage and area excerpts to actual proposed positions'
with (H/'position-delta-draft-v3.json').open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
print('rows',len(d['items']),'component literal',sum(x['anchor_checks']['component_excerpt_matches_gate_phrase'] for x in d['items']),'age literal',sum(x['anchor_checks']['age_excerpt_matches_gate_phrase'] for x in d['items']))
