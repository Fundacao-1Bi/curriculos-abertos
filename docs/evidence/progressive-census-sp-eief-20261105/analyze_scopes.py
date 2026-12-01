#!/usr/bin/env python3
"""Identify historical SP source census evidence without issuing a beta receipt."""
import collections, hashlib, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
rpath = 'var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/sp-curriculo-eief-isbn.json'
cpath = 'docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json'
mpath = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
def read(path): return json.loads((ROOT / path).read_text())
def sha(path): return hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
r,c,m=map(read,(rpath,cpath,mpath))
rows=[]
for u in r['document_inventory']['units']:
    if not u['unit_id'].endswith(':definitions'): continue
    ids={x['item_id'] for x in u['item_checks']}
    samples=[s for s in m['verification']['samples'] if s.get('item_id') in ids]
    expected=c['summary']['definition_labels_by_part'].get(u['part'])
    rows.append({'part':u['part'],'page_ranges':u['page_ranges'],
                 'primary_pdf_code_definition_count':expected,
                 'historical_receipt_item_checks':len(ids),
                 'counts_agree':expected == len(ids) == u['expected_record_count'],
                 'historical_sample_item_ids':sorted({s['item_id'] for s in samples}),
                 'sample_count':len(samples),'unit_id':u['unit_id']})
output={'source_id':r['source_id'],'source_sha256':r['artifact_sha256'],
        'receipt':{'path':rpath,'sha256':sha(rpath)},'primary_census':{'path':cpath,'sha256':sha(cpath)},
        'manifest':{'path':mpath,'sha256':sha(mpath)},'parts':rows,
        'interpretation':'Code definitions are independently counted in the PDF; receipt checks bind extracted IDs. Counts do not prove that all learning kinds or risk strata in each component have been exhaustively covered.',
        'unresolved':['The target scope includes all eligible learning records, not just coded definitions; reconcile each item set before emitting a contract census.', 'Sample existence is not proof of current literal validation or of stratification by age, grade, table continuity and other risk.', 'Four EF components have no historical samples among these definition IDs; create and verify anchored samples before accepting those strata.', 'Original census uses automated primary-document methods and historic review, not a new independent human pedagogical review.'],
        'progressive_census_emitted':False}
p=Path(__file__).with_name('scope-analysis.json')
if p.exists(): raise SystemExit('report exists; preserve immutable evidence')
p.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'parts':len(rows),'expected_count':sum(x['primary_pdf_code_definition_count'] for x in rows),'matching':sum(x['counts_agree'] for x in rows),'parts_without_samples':[x['part'] for x in rows if not x['sample_count']]},ensure_ascii=False))
