#!/usr/bin/env python3
"""Exercise vertical-cell verifier on seven primary PDF rows and negatives."""
import copy, hashlib,json,sys
from pathlib import Path
import pymupdf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'pipeline'))
from position_evidence import verify_vertical_year_position

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text())
report=read(HERE/'sample-report.json'); receipt_path=ROOT/'var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/sp-curriculo-eief-isbn.json'; receipt=read(receipt_path)
pdf_path=ROOT/'data/raw/SP/sp-curriculo-eief-isbn.pdf'
assert sha(receipt_path)==report['receipt_sha256'] and sha(pdf_path)==report['artifact_sha256']
checks={x['item_id']:x for u in receipt['document_inventory']['units'] for x in u['item_checks']}
rows=[]
with pymupdf.open(pdf_path) as pdf:
 for sample in report['samples']:
  if sample['position_evidence_literal_check']:continue
  item={'source_id':report['source_id'],'evidence':checks[sample['item_id']]['evidence']}; pos=sample['position'][0]
  valid=verify_vertical_year_position(item,pos,report['source_id'],pdf)
  wrong_year=copy.deepcopy(pos);wrong_year['years']=[1] if pos['years']!=[1] else [2]
  wrong_source=copy.deepcopy(pos);wrong_source['position_evidence'][0]['source_id']='different-source'
  wrong_excerpt=copy.deepcopy(pos);wrong_excerpt['position_evidence'][0]['excerpt']='9º'
  wrong_row=copy.deepcopy(item)
  for e in wrong_row['evidence']:e['page']=e['page']+1
  negatives={'wrong_year_rejected':not verify_vertical_year_position(item,wrong_year,report['source_id'],pdf),'wrong_source_rejected':not verify_vertical_year_position(item,wrong_source,report['source_id'],pdf),'wrong_excerpt_rejected':not verify_vertical_year_position(item,wrong_excerpt,report['source_id'],pdf),'wrong_row_rejected':not verify_vertical_year_position(wrong_row,pos,report['source_id'],pdf)}
  rows.append({'item_id':sample['item_id'],'page':sample['page'],'code':sample['code'],'valid':valid,'negative_controls':negatives})
assert len(rows)==7 and all(r['valid'] and all(r['negative_controls'].values()) for r in rows)
output={'publication_manifest_sha256':report['manifest_sha256'],'sample_report_sha256':sha(HERE/'sample-report.json'),'receipt_sha256':sha(receipt_path),'pdf_sha256':sha(pdf_path),'verifier_sha256':sha(ROOT/'pipeline/position_evidence.py'),'actor_type':'automated','samples':rows,'passed':True,'limits':['Uses previously ECA-bound sample IDs and text with receipt body evidence; separately reconcile full ECA evidence fields before applying this verifier to the bundle.','Does not alter gate, source, candidate or publication.']}
p=HERE/'vertical-checker-report.json'
with p.open('x') as f:json.dump(output,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'positive_cases':len(rows),'negative_controls':sum(len(r['negative_controls']) for r in rows),'sha256':sha(p)}))
