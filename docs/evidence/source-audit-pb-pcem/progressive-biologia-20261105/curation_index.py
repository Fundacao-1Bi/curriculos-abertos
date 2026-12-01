#!/usr/bin/env python3
"""Index verified PB Biology deltas without composing a source receipt."""
import hashlib,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[4];D=pathlib.Path(__file__).resolve().parent
pins={'primary-paragraph-census.json':'36f74e7e6e4262b4e8f90aa7d2472f50a271c6512dcc019f6c54d03bf86d533d',
 'census-comparison.json':'0e9c985aefb2dd5ec0c3c6319db1420efea53aafe1f15e8ddf3ffe3c14aab309',
 'p317-segmentation-proposal.json':'c841d037f6c53336e6c2e5faf20fefc206eaf40e6f84d1de67b7fa8ca8393331',
 'p322-delta-candidate.json':'27c9feb5509904029f098250116370f75198b487b345dc0061489ff230d18c28',
 'p322-delta-verification.json':'37be0d036a9b87c7acc69955b47353551cda9d2988b2d071b68987d0e04b6e3f',
 'p325-hyphen-delta-candidate.json':'6192aa0a10b5c8d9b883a0e9e3f4d4047d00f2842d4e9f1ce965e243e58b7ab6',
 'p325-hyphen-verification.json':'2acba3af0ab4ad60aeda3ebec07314ce14d3ed46f9456443922cf259d0c13408',
 'biology-sample-sidecar.json':'0eb250dc466f4e0ba3d514b9c30c13107f7a7cf945661110fdceed4514cebf41',
 'biology-sample-verification.json':'cb4c04238b170ad0e262abae08e46061c2aa85794d5950f8bb4c88163f60a956'}
peer=ROOT/'var/jobs/pb-pcem-biology-peer-20261105/census-peer-review.json';peer_sha='b25324ca375959241c6531d2113ad432a6c43b62a1b1928eb51980daf8b57661'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for name,pin in pins.items():
 if sha(D/name)!=pin:raise ValueError('artifact mismatch '+name)
if sha(peer)!=peer_sha:raise ValueError('census peer mismatch')
data={name:json.loads((D/name).read_text()) for name in pins}
census=data['primary-paragraph-census.json'];compare=data['census-comparison.json'];seg=data['p317-segmentation-proposal.json'];split=data['p322-delta-candidate.json'];hyphens=data['p325-hyphen-delta-candidate.json'];samples=data['biology-sample-sidecar.json']
for name in ('p322-delta-verification.json','p325-hyphen-verification.json','biology-sample-verification.json'):
 r=data[name]
 if not all(c.get('rejected') is True for c in r['negative_controls']):raise ValueError('failed negative control '+name)
if not data['p322-delta-verification.json']['candidate_passed'] or not data['p325-hyphen-verification.json']['candidate_passed']:raise ValueError('delta verification failed')
if data['biology-sample-verification.json']['status']!='passed_with_limits':raise ValueError('sample verification failed')
keys=[split['replacement']['key']]+[x['key'] for x in hyphens['changes']];add=split['addition']['key']
if len(set(keys+[add]))!=len(keys)+1:raise ValueError('delta overlap')
if seg['status']!='editorial_decision_pending_not_ingestible':raise ValueError('ambiguous segmentation was incorrectly approved')
sampled={x['item_id'] for x in samples['samples']}; targetids={f'ca:pb-pcem:section:{k}' for k in keys+[add]}
if sampled & targetids:raise ValueError('sample depends on changed item')
report={'status':'curation_only_not_receipt_not_publication','source_id':'pb-pcem','artifact_sha256':census['artifact_sha256'],
 'historical_receipt_id':samples['publication'],'historical_receipt_sha256':samples['manifest_sha256'],
 'scope':'Biology FGB, printed physical pages 316–328','source_paragraph_units':census['count'],
 'adapter_objectives':compare['adapter_objective_count'],'exact_unique_matches':compare['exact_unique_matches'],
 'unmatched_source_units':len(compare['unmatched_source_units']),'unmatched_adapter_records':len(compare['unmatched_adapter_items']),
 'census_peer_sha256':peer_sha,'source_changes':{'replace_existing_keys':keys,'add_key':add,
 'order_note':'New item source_order must be assigned and verified in the actual source update; do not rewrite untouched records implicitly.'},
 'sample_count':len(samples['samples']),'sample_refs_changed_items':0,
 'inputs':{str((D/name).relative_to(ROOT)):pin for name,pin in pins.items()},
 'pending':['p317: decide a uniform editorial rule before merging or deleting any ID.',
 'p322: bind new record to a successor receipt, verify source_order, relations, samples, hierarchy and preserve out-of-target data.',
 'p325: add source-verified typographic equivalence support to ingest before using corrected canonical text with unchanged literal excerpts.',
 'Rebuild or safely validate PB cache under current parser configuration; old receipt is pinned to a different base and cannot be repinned.',
 'Complete independent source census and stratified samples across all expected scopes; no national acceptance has been established.'],
 'limits':['This index does not apply a delta, update adapters/caches, create a receipt or change any publication.',
 'Automated peer review and negative controls do not substitute for human pedagogical review or full-source reconciliation.']}
p=D/'curation-index.json'
with p.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'path':str(p.relative_to(ROOT)),'sha256':sha(p),'status':report['status'],'samples':report['sample_count'],'source_changes':report['source_changes']}))
