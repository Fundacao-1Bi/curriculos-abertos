#!/usr/bin/env python3
"""Compare uncoded eligible IDs to independently derived historical receipt units."""
import hashlib,json
from pathlib import Path
D=Path(__file__).parent; R=D.resolve().parents[2]; h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
I=D/'census-scopes.json'; P=R/'var/jobs/common-base-sp-refresh-20261105-r1/reconciliation/sp-curriculo-em-isbn.json';C=R/'docs/evidence/source-audit-sp-whole/sp-em/sp-em-primary-census.json';V=R/'docs/evidence/source-audit-sp-whole/sp-em/sp-em-independent-verification.json'; O=D/'uncoded-reconciliation.json'
assert not O.exists() and h(P)=='e3e8d74770e37d1fb5e1dd97ebeeaf046f31a81897f5888a0fc989d46a6de7d0' and h(C)=='c4c806d87847c17f97b71badb6a3d2300e1fe07e527cdafb7653f451cc1001ae' and h(V)=='9e1a14ea6bcf087c3c5420b8c98ac1c4d016a0a729753f96ca7eeddc2edb6c41'
i=json.loads(I.read_text());p=json.loads(P.read_text());c=json.loads(C.read_text());v=json.loads(V.read_text());assert v['passed'] and p['v2_gate_result']['whole_source_reconciled']
uncoded={x['id']:x for x in i['uncoded_eligible']};assert len(uncoded)==34
wanted=['sp-curriculo-em-isbn:fgb-lgg:competencies','sp-curriculo-em-isbn:fgb-mat:competencies','sp-curriculo-em-isbn:fgb-cnt:competencies','sp-curriculo-em-isbn:fgb-chs:competencies','sp-curriculo-em-isbn:list:general-competencies','sp-curriculo-em-isbn:list:cnt-specific-competencies']
units={u['unit_id']:u for u in p['document_inventory']['units'] if u['unit_id'] in wanted};assert set(units)==set(wanted)
res=[];seen=set()
for uid in wanted:
 u=units[uid];checks=u['item_checks']; ids={x['item_id'] for x in checks}; selected=ids & uncoded.keys(); labels=ids-uncoded.keys();assert not (seen&selected);seen.update(selected)
 res.append({'unit_id':uid,'receipt_expected_count':u['expected_record_count'],'basis':u['denominator']['method'],'source_inventory_path':u['denominator']['source_inventory_path'],'source_inventory_sha256':u['denominator']['source_inventory_sha256'],'uncoded_learning_count':len(selected),'ids':sorted(selected),'other_unit_record_ids':sorted(labels),'source_evidence':u['denominator']['evidence']})
report={'source_id':p['source_id'],'artifact_sha256':p['artifact_sha256'],'candidate':i['candidate'],'manifest_sha256':i['manifest_sha256'],'receipt_sha256':h(P),'census_sha256':h(C),'historical_independent_verifier_sha256':h(V),'census_scope_report_sha256':h(I),'units':res,'matched_uncoded_count':len(seen),'unmatched_uncoded_ids':sorted(uncoded.keys()-seen),'limits':['This matches record IDs to historical independent denominator units, not a new primary visual audit of all 34 texts or locations.','Candidate scope labels and their documentary extent still require independent position interpretation.','Counts include curricular competencies and cannot be treated as counts of coded skills or as scope-level progressive acceptance.','The two additional receipt items are list captions and are not learning records.']}
O.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'matched':len(seen),'unmatched':len(report['unmatched_uncoded_ids']),'unit_counts':[x['uncoded_learning_count'] for x in res]}))
