import copy,hashlib,json,re
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
a=(H/'legacy-sp-sample-inventory.json').read_bytes();inv=json.loads(a);assert inv['manifest_sha256']=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
s=(R/'data/manifests/uncoded/sp-eief-structured-v4-items.json').read_bytes();assert sha(s)=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7';side={x['key']:x for x in json.loads(s)['items']}
d=(H/'position-delta-draft-v4.json').read_bytes();assert sha(d)=='841eee86cb3d47ae2bad5b584421b7776790bcc9afb0824830eee7bf62b4b642';v=json.loads(d);generic=v['items'][0]['proposed_positions'][0]['position_evidence'][:2];ts=next(x for x in v['items'] if x['code']=='EI02TS01')['proposed_positions'][0]['position_evidence'][-1]
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==v['source_sha256'];doc=fitz.open(pdf);rows=[];context=[]
for sample in inv['samples']:
 if sample.get('source_id')!='sp-curriculo-eief-isbn' or sample.get('stage')!='EI':continue
 item=inv['preimages'][sample['item_id']]['item']
 if item['kind']!='objetivo_aprendizagem':context.append({'sample':sample,'item_sha256':inv['preimages'][item['id']]['canonical_sha256'],'kind':item['kind']});continue
 ctx=item['source_context'];field=side[ctx['campo_heading_key']]['evidence'][0];age=side[ctx['age_header_key']]['evidence'][0];pos=copy.deepcopy(item['positions']);pos[0]['position_evidence']=generic+[field,age]+([ts] if pos[0]['component']=='Traços, sons, cores e formas' else [])
 body=next(e for e in item['evidence'] if e.get('evidence_role')!='code_locator'); clip=doc[body['page']-1].get_text('text',clip=fitz.Rect(body['bbox']));compact=lambda t:re.sub(r'\s+','',t)
 matches=list(re.finditer(r'(?<=\w)-\s+(?=\w)',item['text']));corrected=re.sub(r'(?<=\w)-\s+(?=\w)','',item['text'])
 rows.append({'sample_preimage':sample,'item_preimage':item,'item_preimage_sha256':inv['preimages'][item['id']]['canonical_sha256'],'proposed_positions':pos,'proposed_positions_sha256':sha(canon(pos)),'native_clip_sha256':sha(clip.encode()),'current_text_exact_ignoring_whitespace':compact(item['text']) in compact(clip),'line_wrap_candidates':[{'start':m.start(),'end':m.end()} for m in matches],'proposed_corrected_text':corrected if matches else None,'requires_independent_review':True})
assert len(rows)==16 and len(context)==13
out={'source_sha256':v['source_sha256'],'manifest_sha256':inv['manifest_sha256'],'inventory_sha256':sha(a),'items':rows,'preserved_context_samples':context,'status':'draft_uninstalled','limits':['No legacy sample invalidated. Proposed joins are unreviewed; native literal check does not establish lexical or position scope.','Thirteen context samples are preserved and require no reclassification by this draft.','Independently reviewed position and text proofs, integration preconditions and censo remain required.']}
with (H/'legacy-ei-review-batch.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('learning',len(rows),'context',len(context),'wrap',sum(bool(x['line_wrap_candidates']) for x in rows),'literal',sum(x['current_text_exact_ignoring_whitespace'] for x in rows))
