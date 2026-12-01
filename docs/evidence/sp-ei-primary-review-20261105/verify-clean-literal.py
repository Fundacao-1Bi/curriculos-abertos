import hashlib,json,re
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest()
a=(H/'text-remediation-draft.json').read_bytes();assert sha(a)=='17c18a41da26f960c47505d5b90cb4dd59b464b19fa6de04d34392585ca69f5d';s=json.loads(a)
b=(H/'position-delta-draft-v4.json').read_bytes();assert sha(b)==s['position_draft_sha256'];d={x['item_id']:x for x in json.loads(b)['items']}
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==s['source_sha256'];doc=fitz.open(pdf);rows=[]
for sample in s['sample_drafts']:
 if sample['literal_text_in_page'] is not True:continue
 item=d[sample['item_id']]['preimage']['item'];e=next(e for e in item['evidence'] if e.get('evidence_role')!='code_locator');native=doc[e['page']-1].get_text('text',clip=fitz.Rect(e['bbox']));clean=lambda t:re.sub(r'\s+','',t)
 rows.append({'item_id':item['id'],'code':item['code'],'text_sha256':sha(item['text'].encode()),'page':e['page'],'bbox':e['bbox'],'native_clip_sha256':sha(native.encode()),'exact_text_with_whitespace_removed':clean(item['text']) in clean(native)})
assert len(rows)==9
out={'source_sha256':s['source_sha256'],'draft_sha256':sha(a),'items':rows,'limits':['Whitespace ignored; punctuation, hyphens, accents and spelling retained.','Automated native text comparison is not a visual text review or evidence of installed sample.']}
with (H/'clean-literal-check.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(sum(x['exact_text_with_whitespace_removed'] for x in rows),'of',len(rows))
