import copy,hashlib,json,sys
from pathlib import Path
R=Path(__file__).resolve().parents[3];H=Path(__file__).parent;sys.path.insert(0,str(R/'pipeline'))
from typographic_span_proof import verify_typographic_span_package
sha=lambda b:hashlib.sha256(b).hexdigest();enc=lambda x:json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
D=H/'typographic-package-v3-all';candidate=json.loads((D/'candidate.json').read_bytes());review=json.loads((D/'review-adapted.json').read_bytes());sample=(D/'sample.json').read_bytes();side=(R/'data/manifests/uncoded/sp-eief-structured-v4-items.json').read_bytes();pdf=(R/'data/raw/SP/sp-curriculo-eief-isbn.pdf').read_bytes()
def verify(c,r):
 cb=enc(c);r['candidate_sha256']=sha(cb);rb=enc(r);blobs={'candidate':cb,'review':rb,'sample':sample,'source_sidecar':side,'pdf':pdf}
 return verify_typographic_span_package(candidate_bytes=cb,review_bytes=rb,sample_bytes=sample,source_sidecar_bytes=side,pdf_bytes=pdf,expected_hashes={k:sha(v) for k,v in blobs.items()})
assert verify(copy.deepcopy(candidate),copy.deepcopy(review))['verified_spans']==11
results={}
for mutation in ['reuse_ordinal','duplicate_offset','wrong_offset','omit_decision','bad_ordinal']:
 c=copy.deepcopy(candidate);r=copy.deepcopy(review);x=next(i for i in c['items'] if i['code']=='EI02ET08');y=next(i for i in r['items'] if i['code']=='EI02ET08')
 if mutation=='reuse_ordinal':x['changes'][1]['primary_evidence'][0]['boundary_ordinal']=0
 if mutation=='bad_ordinal':x['changes'][1]['primary_evidence'][0]['boundary_ordinal']=2
 if mutation=='duplicate_offset':y['joins'][1]['start']=y['joins'][0]['start'];y['joins'][1]['end']=y['joins'][0]['end']
 if mutation=='wrong_offset':y['joins'][1]['start']+=1
 if mutation=='omit_decision':y['joins'].pop()
 try:verify(c,r);results[mutation]=False
 except ValueError:results[mutation]=True
assert all(results.values())
with (D/'occurrence-negative-controls.json').open('x') as f:json.dump(results,f,indent=2);f.write('\n')
print('adversarial negatives',sum(results.values()),'of',len(results))
