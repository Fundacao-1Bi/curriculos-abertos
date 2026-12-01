import hashlib,json,re,sys
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from typographic_span_proof import verify_typographic_span_package
sha=lambda b:hashlib.sha256(b).hexdigest();canon=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
a=(H/'text-remediation-draft.json').read_bytes();assert sha(a)=='17c18a41da26f960c47505d5b90cb4dd59b464b19fa6de04d34392585ca69f5d';draft=json.loads(a)
b=(R/'docs/evidence/sp-ei-independent-scope-review-20261105/lexical-review.json').read_bytes();assert sha(b)=='ac8c1da2b11ae27e7ed9a2f09aebd757cbf696f4856e1cd8dac66f1947e72de8';peer=json.loads(b);assert peer['candidate_sha256']==sha(a)
side=(R/'data/manifests/uncoded/sp-eief-structured-v4-items.json').read_bytes();assert sha(side)=='e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7';pdf=(R/'data/raw/SP/sp-curriculo-eief-isbn.pdf').read_bytes();assert sha(pdf)==draft['source_sha256'];doc=fitz.open(stream=pdf,filetype='pdf');by={x['item_id']:x for x in peer['items']};sideitems={f"ca:sp-curriculo-eief-isbn:section:{x['key']}":x for x in json.loads(side)['items']};samples=[];items=[]
for row in draft['items']:
 if row['code']=='EI02ET08':continue
 x=by[row['item_id']];old=sideitems[row['item_id']];assert old['text']==row['original_text'] and x['before_text_sha256']==row['original_text_sha256'] and x['proposed_text_sha256']==row['proposed_text_sha256']; ev=next(e for e in row['source_evidence'] if e.get('evidence_role')!='code_locator');clip=doc[ev['page']-1].get_text('text',clip=fitz.Rect(ev['bbox']));assert sha(clip.encode())==x['clip_text_sha256']
 changes=[]
 for j in x['joins']:
  stored=j['stored'];start=row['original_text'].find(stored,max(0,j['start']-40));assert start>=0 and start<=j['start']<start+len(stored);left,right=stored.split('- ',1);match=re.search(re.escape(left)+r'-[ \t]*\n[ \t]*'+re.escape(right),clip,re.I);assert match
  changes.append({'start':start,'end':start+len(stored),'printed_flattened':stored,'replacement':j['adjudicated_word'],'decision':'join','decision_actor_id':'agent:sp-ei-typographic-proposal','primary_evidence':[{'source_id':'sp-curriculo-eief-isbn','page':ev['page'],'bbox':ev['bbox'],'clip_text_sha256':sha(clip.encode()),'literal_physical_boundary':match.group()}]})
 samples.append({'item_id':row['item_id'],'source_id':'sp-curriculo-eief-isbn','code':row['code'],'text_sha256':row['original_text_sha256'],'evidence':row['source_evidence']})
 items.append({'item_id':row['item_id'],'source_id':'sp-curriculo-eief-isbn','code':row['code'],'before_text':row['original_text'],'before_text_sha256':row['original_text_sha256'],'proposed_text':row['proposed_text'],'proposed_text_sha256':row['proposed_text_sha256'],'position_change':False,'code_change':False,'changes':changes})
out=H/'typographic-package-v2-five';out.mkdir(exist_ok=False)
def write(name,obj):
 raw=canon(obj);p=out/name
 with p.open('xb') as f:f.write(raw)
 return raw
sample=write('sample.json',{'manifest_sha256':draft['manifest_sha256'],'artifact_sha256':draft['source_sha256'],'samples':samples})
candidate=write('candidate.json',{'source_id':'sp-curriculo-eief-isbn','kind':'isolated-proposal-not-integrated','source_sha256':draft['source_sha256'],'base_manifest_sha256':draft['manifest_sha256'],'sample_sidecar_sha256':sha(sample),'input_sidecar_sha256':sha(side),'items':items,'derivation_original_draft_sha256':sha(a)})
review=write('review-adapted.json',{'source_sha256':peer['source_sha256'],'candidate_sha256':sha(candidate),'actor_id':peer['actor_id'],'actor_type':peer['actor_type'],'result':peer['result'],'samples':len(items),'decisions':sum(len(x['changes']) for x in items),'items':[x for x in peer['items'] if x['code']!='EI02ET08'],'original_review_sha256':sha(b),'adaptation':'mechanical conversion: review decisions unchanged for selected five; repeated-span item retained separately and excluded'})
args={'candidate_bytes':candidate,'review_bytes':review,'sample_bytes':sample,'source_sidecar_bytes':side,'pdf_bytes':pdf,'expected_hashes':{'candidate':sha(candidate),'review':sha(review),'sample':sha(sample),'source_sidecar':sha(side),'pdf':sha(pdf)}}
result=verify_typographic_span_package(**args)
with (out/'verification.json').open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(result['verified_items'],result['verified_spans'])
