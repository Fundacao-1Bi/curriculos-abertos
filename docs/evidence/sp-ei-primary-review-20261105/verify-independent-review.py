import hashlib,json
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
r=(R/'docs/evidence/sp-ei-independent-scope-review-20261105/review.json').read_bytes();assert sha(r)=='07b453f4fbdc85576fd18af53d0d360026cce239d9a975f5864f189216d424bc';review=json.loads(r)
d=(H/'position-delta-draft-v4.json').read_bytes();assert sha(d)==review['position_draft_sha256'];draft=json.loads(d)
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())==review['source_sha256']==draft['source_sha256'];doc=fitz.open(pdf)
material=(H/'visual-review-material.json').read_bytes();assert sha(material)==review['visual_material_sha256'];pages={x['page']:x for x in json.loads(material)['pages']}
for page in review['pages']:
 n=page['page'];p=pages[n];pix=doc[n-1].get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False)
 assert sha(pix.samples)==p['samples_sha256']==page['samples_sha256'];assert sha((R/p['path']).read_bytes())==p['png_sha256']==page['png_sha256']
expected={x['item_id']:x for x in draft['items']};observed={x['item_id']:x for x in review['items']};assert len(expected)==len(observed)==15 and set(expected)==set(observed)
for id,x in expected.items():
 y=observed[id];item=x['preimage']['item'];position=item['positions'][0]
 assert y['canonical_item_sha256']==sha(canon(item))==x['preimage']['canonical_item_sha256']
 assert y['positions_preimage_sha256']==sha(canon(item['positions']))==x['positions_preimage_sha256']
 assert y['code']==item['code'] and y['component']==position['component'] and y['age_group']==position['age_group']
 assert y['header_page']==x['header_page'] and y['item_page']==x['item_page'] and y['column_ordinal']==x['source_context']['column_ordinal']
 assert y['scope_verdict']=='observed_field_and_age_column_match' and y['scope_rationale'].strip() and y['text_verdict']=='pending_independent_word_by_word_visual_review'
report={'review_sha256':sha(r),'position_draft_sha256':sha(d),'source_sha256':sha(pdf.read_bytes()),'verified_pages':len(pages),'verified_item_bindings':len(expected),'checks':['full-page RGB rerender samples and PNG hash','complete item and position preimage hashes','field, age, code, pages, column, reviewer and text pending matched'],'limits':['Checks authenticity and binding, not correctness of review judgment.','This review is not a gate-compatible position attestation and does not validate sample text or authorize installation.']}
with (H/'independent-review-binding.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('bound',len(expected),'pages',len(pages))
