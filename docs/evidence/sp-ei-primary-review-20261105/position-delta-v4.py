import hashlib,json,sys
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from progressive_literal_attestation import _phrase_in
sha=lambda b:hashlib.sha256(b).hexdigest();raw=(H/'position-delta-draft-v3.json').read_bytes();assert sha(raw)=='29d106284f9f92f693e36a53c18c9fa5d86c0f4c5a9b4f7fc3a043e08a8c7474';d=json.loads(raw)
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==d['source_sha256'];doc=fitz.open(pdf);page=doc[45];value='Traços, sons, cores e formas';boxes=page.search_for(value);assert len(boxes)==1
rect=boxes[0];native=page.get_text('text',clip=rect);assert _phrase_in(value,native)
anchor={'source_id':'sp-curriculo-eief-isbn','page':46,'bbox':list(rect),'excerpt':value,'method':'pymupdf-native-text-clip-v1','section':'Apresentação dos campos de experiências'}
count=0
for item in d['items']:
 pos=item['proposed_positions'][0]
 if pos['component']!=value:continue
 pos['position_evidence'].append(anchor)
 item['anchor_checks']['component_alternate_p46_literal']=_phrase_in(pos['component'],native)
 item['component_alternate_note']='p.46 nomeia o campo literalmente; o cabeçalho da tabela p.49 contém ponto, e permanece preservado para análise do vínculo e abrangência. A identidade entre apresentação e tabela exige revisão documental independente.'
 count+=1
assert count==3
d['previous_draft_v3_sha256']=sha(raw);d['status']='draft_uninstalled_pending_independent_review';d['method']+='; native alternate component anchor p46 for TS; table mapping not assumed'
with (H/'position-delta-draft-v4.json').open('x') as f:json.dump(d,f,ensure_ascii=False,indent=2);f.write('\n')
print('alternate TS anchors',count,'literal native p46',repr(native))
