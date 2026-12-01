#!/usr/bin/env python3
"""Prepare unbound sample drafts; do not create a RAW receipt or publication."""
import copy,hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
inputs={
 'candidate':(HERE/'hyphenation-delta-candidate.json','47cb2a3009103968752e197228cb1d27a058da480c32deea13e7f94ea2ce6d65'),
 'review':(ROOT/'var/jobs/sp-hyphen-peer-20261105/peer-review.json','12b71800f7bbc57701d4c076adc318fc1f91c99e80edb3697b1e74af07b39cdb'),
 'sample':(HERE/'sample-sidecar.json','2496baed76fb397efd30a4faead391160a2f619801f81142db7f9d5afbbf7109'),
 'source_sidecar':(ROOT/'data/manifests/uncoded/sp-eief-structured-v4-items.json','e959cb409a1cfdff60c28f25a8545ffdb71e96c0f231336ff1f0238056e0b9e7'),
 'component_census':(ROOT/'docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json','6c652a2f66b47294dea83f62c38cdcb19077c902add042afe01ebe5cfcb0014a'),
 'report':(HERE/'equivalence-gate-eca-verification-v5.json','603fd242926f9e4ec63906c4e45a28597b2cdd9e1f6d9db5bdb276e11a0dea61'),
 'vector_report':(HERE/'equivalence-vector-local-verification.json','8f496225672b493df6eb32efa60dcc58e6957868900032ee43773b03d7964b5f')}
for name,(path,expected) in inputs.items():
 if sha(path)!=expected:raise ValueError('input pin mismatch: '+name)
report=json.loads(inputs['report'][0].read_text()); vector=json.loads(inputs['vector_report'][0].read_text()); candidate=json.loads(inputs['candidate'][0].read_text()); original=json.loads(inputs['sample'][0].read_text())
if (report['reviewed_items_passed']!=19 or report['negative_controls_rejected']!=133 or report['published_data_changed'] is not False
    or vector['base_report_sha256']!=inputs['report'][1] or vector['reviewer_sha256']!=sha(ROOT/'pipeline/progressive_typographic_equivalence.py')
    or vector['samples_passed']!=19 or vector['source_data_modified'] is not False):raise ValueError('gate proof missing or stale')
pins={name:{'path':str(path.relative_to(ROOT)),'sha256':expected} for name,(path,expected) in inputs.items() if name not in ('report','vector_report')}
proposals={row['item_id']:row for row in candidate['items']};samples={row['item_id']:row for row in original['samples']}
if len(proposals)!=19 or not set(proposals)<=set(samples):raise ValueError('sample set mismatch')
out=[]
for item_id in sorted(proposals):
 p=proposals[item_id];sample=copy.deepcopy(samples[item_id])
 if sample['text_sha256']!=p['before_text_sha256']:raise ValueError('before mismatch')
 sample['text_sha256']=p['proposed_text_sha256'];sample['literal_text_in_page']=False
 sample['typographic_equivalence']={'version':'reviewed-line-wrap-spans/1',**pins}
 out.append(sample)
result={'kind':'unbound-reviewed-typographic-sample-drafts','source_id':candidate['source_id'],'source_sha256':candidate['source_sha256'],'base_publication':candidate['base_publication'],'base_manifest_sha256':candidate['base_manifest_sha256'],'proof_report_sha256':inputs['report'][1],'vector_report_sha256':inputs['vector_report'][1],'samples':out,'limits':['Not a RAW-bound sidecar and not an ingestion input.','Each sample uses literal_text_in_page=false; the exact original evidence is preserved and a pinned reviewed equivalence is required.','A future RAW must contain each corrected item and its identity/hash before these drafts can be bound.','No source completeness or national acceptance is asserted.']}
output=HERE/'reviewed-sample-drafts-unbound-v4.json'
with output.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'items':len(out),'sha256':sha(output),'output':str(output.relative_to(ROOT))}))
