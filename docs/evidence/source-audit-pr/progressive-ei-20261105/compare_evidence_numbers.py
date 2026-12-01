#!/usr/bin/env python3
"""Compare evidence objects with exact decimal numbers and strict booleans."""
from pathlib import Path
import decimal,hashlib,json
ROOT=Path(__file__).resolve().parents[4]; path=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/binding-v2.json';raw=path.read_bytes();assert hashlib.sha256(raw).hexdigest()=='82214c00d26f116315dbcf3210ea41e3d60999639027c2c574d71208a1fcc3dc'
d=json.loads(raw,parse_int=decimal.Decimal,parse_float=decimal.Decimal)
def equal(a,b):
 if isinstance(a,bool) or isinstance(b,bool):return type(a) is type(b) and a==b
 if isinstance(a,decimal.Decimal) and isinstance(b,decimal.Decimal):return a==b
 if type(a) is not type(b):return False
 if isinstance(a,dict):return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
 if isinstance(a,list):return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
 return a==b
assert equal(decimal.Decimal('276'),decimal.Decimal('276.0'))
assert not equal(True,decimal.Decimal(1))
assert not equal(decimal.Decimal('1.00000000000000001'),decimal.Decimal('1.00000000000000002'))
rows=[{'id':x['id'],'equal_by_decimal_values':equal(x['adapter_evidence'],x['eca_evidence'])} for x in d['mismatched_fields']]
out={'binding_v2_sha256':hashlib.sha256(raw).hexdigest(),'method':'Parse all JSON numbers as Decimal; compare values exactly, distinguish booleans, preserve arrays, object keys and strings.','expected_mismatches':7,'rows':rows,'all_evidence_values_equal':len(rows)==7 and all(x['equal_by_decimal_values'] for x in rows),'negative_controls':['bool differs from 1','different high-precision decimals differ'],'limitations':['Value comparison does not prove original byte serialization is identical.','Evidence comparison does not independently validate physical position or document completeness.']}
p=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/evidence-number-comparison.json'
with p.open('x',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'all_evidence_values_equal':out['all_evidence_values_equal'],'count':len(rows)}))
