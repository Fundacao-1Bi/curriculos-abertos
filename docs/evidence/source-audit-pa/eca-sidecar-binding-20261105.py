#!/usr/bin/env python3
"""Bind PA's reviewed sidecar to two pinned ECA shards; no corpus is written."""
import copy
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
SIDECAR = 'data/manifests/uncoded/pa-dcepa-habilidades-v1-combined-items.json'
PDF = 'data/raw/PA/pa-dcepa-ei-ef.pdf'
PINS = {BASE:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
 SIDECAR:'7294cebd0c8cd3008c7f9498312cd66268843aeabcbd94c4a158651cd7de9ed6',
 PDF:'6b101a029e7fc40b10feb79969309251337eb01fc2491c9e0b38563094fa8ec5'}
SOURCE = 'pa-dcepa-ei-ef'


def sha(b): return hashlib.sha256(b).hexdigest()
def require(ok, message):
 if not ok: raise ValueError(message)


def bind(sidecar, records):
 require(sidecar.get('source_id') == SOURCE and sidecar.get('artifact_sha256') == PINS[PDF], 'sidecar identity')
 items=sidecar.get('items'); require(isinstance(items,list), 'invalid sidecar items')
 index={}
 for record in records:
  ident=record.get('id'); require(isinstance(ident,str) and ident not in index, 'duplicate ECA ID')
  index[ident]=record
 seen=set(); counts={}; matched=[]
 for item in items:
  key=item.get('key'); require(isinstance(key,str) and key and key not in seen, 'missing/duplicate key'); seen.add(key)
  ident=f'ca:{SOURCE}:section:{key}'; target=index.get(ident)
  require(isinstance(target,dict) and target.get('source_id')==SOURCE, f'missing ECA item {key}')
  require(item.get('source_id')==SOURCE and item.get('artifact_sha256')==PINS[PDF], f'sidecar source mismatch {key}')
  for field in ('text','kind','code','positions','source_context'):
   require(item.get(field)==target.get(field), f'{field} mismatch {key}')
  parent=f"ca:{SOURCE}:section:{item['parent_key']}" if item.get('parent_key') else item.get('parent_id')
  require(parent==target.get('parent_id'), f'parent mismatch {key}')
  if parent: require(parent in index, f'parent missing {key}')
  ev=copy.deepcopy(item.get('evidence'));require(isinstance(ev,list) and bool(ev) and isinstance(ev[0],dict) and isinstance(item.get('locator'),str), f'invalid evidence {key}')
  # source_uncoded_items substitutes the item's locator in the first evidence;
  # all remaining evidence values must survive without modification.
  ev[0]['locator']=item['locator']
  require(ev==target.get('evidence'), f'evidence mismatch {key}')
  require(all(e.get('source_id')==SOURCE for e in ev), f'evidence source mismatch {key}')
  kind=item.get('kind'); counts[kind]=counts.get(kind,0)+1;matched.append(ident)
 return {'matched':len(matched),'kind_counts':dict(sorted(counts.items())),
         'matched_id_set_sha256':sha(('\n'.join(sorted(matched))+'\n').encode()),
         'candidate_source_records_in_selected_shards':sum(v.get('source_id')==SOURCE for v in records),
         'candidate_other_records_in_selected_shards':sum(v.get('source_id')==SOURCE for v in records)-len(matched)}


def main():
 payload={}
 for path,expected in PINS.items():
  data=(ROOT/path).read_bytes();require(sha(data)==expected, f'input hash {path}'); payload[path]=data
 manifest=json.loads(payload[BASE]);sidecar=json.loads(payload[SIDECAR]);
 require(manifest.get('id')=='ca-update-eca79f490623fc39addc954989d5e83f', 'manifest identity')
 source=[s for s in manifest['sources'] if s.get('id')==SOURCE]
 require(len(source)==1 and source[0].get('sha256')==PINS[PDF] and source[0].get('uncoded_items_path')==SIDECAR,'source binding')
 records=[]; parts=[]
 for name in ('items-00032.jsonl.gz','items-00033.jsonl.gz'):
  hits=[p for p in manifest['parts'] if p.get('kind')=='items' and p.get('path','').endswith('/'+name)];require(len(hits)==1, f'part {name}')
  part=hits[0];compressed=(ROOT/part['path']).read_bytes();raw=gzip.decompress(compressed)
  require(len(compressed)==part['bytes'] and sha(compressed)==part['sha256'] and len(raw)==part['decoded_bytes'] and sha(raw)==part['decoded_sha256'],f'part mismatch {name}')
  lines=raw.splitlines();require(len(lines)==part['records'],f'count {name}')
  records.extend(json.loads(line) for line in lines);parts.append({k:part[k] for k in ('path','sha256','decoded_sha256','records')})
 result=bind(sidecar,records);require(result['matched']==4027,'sidecar count')
 return {'schema':'pa-eca-sidecar-binding-v1','method':'automated exact comparison of selected sidecar fields against pinned ECA shards',
  'manifest_sha256':PINS[BASE],'sidecar_sha256':PINS[SIDECAR],'pdf_sha256':PINS[PDF],
  'script_sha256':sha(Path(__file__).read_bytes()),'parts':parts,'result':result,
  'limits':['Selected shards only; no proof of global absence or uniqueness outside them.',
            'Fields outside text, kind, code, positions, source_context, parent and evidence were not compared.',
            'Other source records in the selected shards were counted but not individually audited.',
            'Confirms selected-field binding, not source completeness or current validity.',
            'Not a review of source PDF text or pedagogy, release approval, relation preservation or promotion.']}

if __name__=='__main__':
 import sys
 output=ROOT/'docs/evidence/source-audit-pa/eca-sidecar-binding-v2-20261105.json'
 data=(json.dumps(main(),ensure_ascii=False,indent=2)+'\n').encode()
 if sys.argv[1:]==['--verify']:
  require(output.read_bytes()==data,'report drift');print(sha(data))
 elif not sys.argv[1:]:
  with output.open('xb') as f:f.write(data)
  print(sha(data))
 else: raise SystemExit('usage: script [--verify]')
