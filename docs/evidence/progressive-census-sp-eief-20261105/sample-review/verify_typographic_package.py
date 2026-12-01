#!/usr/bin/env python3
"""Verify pinned SP proposal and execute independent negative controls."""
import copy,hashlib,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from typographic_span_proof import verify_typographic_span_package

def digest(value):return hashlib.sha256(value).hexdigest()
def encode(value):return json.dumps(value,ensure_ascii=False,sort_keys=True).encode()
def filehash(path):return digest(path.read_bytes())
paths={'candidate':HERE/'hyphenation-delta-candidate.json','review':ROOT/'var/jobs/sp-hyphen-peer-20261105/peer-review.json','sample':HERE/'sample-sidecar.json','source_sidecar':ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json','pdf':ROOT/'data/raw/SP/sp-curriculo-eief-isbn.pdf'}
expected={'candidate':'47cb2a3009103968752e197228cb1d27a058da480c32deea13e7f94ea2ce6d65','review':'12b71800f7bbc57701d4c076adc318fc1f91c99e80edb3697b1e74af07b39cdb','sample':'2496baed76fb397efd30a4faead391160a2f619801f81142db7f9d5afbbf7109','source_sidecar':'e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7','pdf':'f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500'}
blobs={k:p.read_bytes() for k,p in paths.items()}
def run(b,h):return verify_typographic_span_package(candidate_bytes=b['candidate'],review_bytes=b['review'],sample_bytes=b['sample'],source_sidecar_bytes=b['source_sidecar'],pdf_bytes=b['pdf'],expected_hashes=h)
result=run(blobs,expected)
def reject(mutator):
 c=json.loads(blobs['candidate']);r=json.loads(blobs['review']);mutator(c,r)
 b=dict(blobs);h=dict(expected);b['candidate']=encode(c);h['candidate']=digest(b['candidate']);r['candidate_sha256']=h['candidate'];b['review']=encode(r);h['review']=digest(b['review'])
 try:run(b,h)
 except ValueError:return True
 return False
controls={
 'different_code':reject(lambda c,r:c['items'][0].update(code='OTHER')),
 'position_change':reject(lambda c,r:c['items'][0].update(position_change=True)),
 'same_actor':reject(lambda c,r:r.update(actor_id=c['items'][0]['changes'][0]['decision_actor_id'])),
 'missing_independent_decision':reject(lambda c,r:r['items'][0]['joins'][0].update(source_line_boundary_confirmed=False)),
 'source_bbox_changed':reject(lambda c,r:c['items'][0]['changes'][0]['primary_evidence'][0].update(bbox=[0,0,1,1])),
 'source_page_changed':reject(lambda c,r:c['items'][0]['changes'][0]['primary_evidence'][0].update(page=1)),
 'wrong_line_boundary':reject(lambda c,r:c['items'][0]['changes'][0]['primary_evidence'][0].update(literal_physical_boundary='im- portância')),
 'unresolved_decision':reject(lambda c,r:c['items'][0]['changes'][0].update(decision='unresolved')),
 'unreviewed_lexical_join':reject(lambda c,r:r['items'][0]['joins'][0].update(adjudicated_word='other')),
 'unlisted_change_with_new_hash':reject(lambda c,r:c['items'][0].update(proposed_text=c['items'][0]['proposed_text']+'!',proposed_text_sha256=digest((c['items'][0]['proposed_text']+'!').encode()))),
}
assert result['verified_items']==19 and result['verified_spans']==22 and all(controls.values())
output={'actor_type':'automated','method':'Pinned PDF/candidate/peer/sample/sidecar; exact evidence, attestation and span reconstruction; negative tests with rehashed modified candidate and review','input_hashes':expected,'verifier_sha256':filehash(ROOT/'pipeline/typographic_span_proof.py'),'result':result,'negative_controls':controls,'passed':True,'limits':['No changes to corpus, samples, gate, active receipts or publication.','Lexical justification comes from the independently pinned peer attestation; this verifier cannot infer whether a printed hyphen at a line break belongs to a compound.','Context-specific integration must independently verify original item identity and preserve position, relationships, source evidence and text in the final candidate.']}
p=HERE/'typographic-package-verification.json'
if '--verify-only' in sys.argv:
 assert json.loads(p.read_text())==output
else:
 with p.open('x') as f:json.dump(output,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'items':result['verified_items'],'spans':result['verified_spans'],'negative_controls_rejected':sum(controls.values()),'report_sha256':filehash(p)}))
