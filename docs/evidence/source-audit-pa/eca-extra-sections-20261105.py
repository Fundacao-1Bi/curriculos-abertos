#!/usr/bin/env python3
"""Classify PA records outside the reviewed sidecar in two authenticated ECA shards."""
import collections, gzip, importlib.util, json
from pathlib import Path
P=Path(__file__).with_name('eca-sidecar-binding-20261105.py')
spec=importlib.util.spec_from_file_location('binding',P);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def report():
 binding=m.main()  # Recheck inputs, bytes and each sidecar item before classifying extras.
 sidecar=json.loads((m.ROOT/m.SIDECAR).read_bytes())
 ids={f"ca:{m.SOURCE}:section:{i['key']}" for i in sidecar['items']}
 extras=[]
 for part in binding['parts']:
  compressed=(m.ROOT/part['path']).read_bytes(); raw=gzip.decompress(compressed)
  m.require(m.sha(compressed)==part['sha256'] and m.sha(raw)==part['decoded_sha256'], 'part changed')
  lines=raw.splitlines();m.require(len(lines)==part['records'],'part record count')
  for line in lines:
   r=json.loads(line)
   if r.get('source_id')==m.SOURCE and r['id'] not in ids:extras.append(r)
 m.require(len(extras)==361 and len({r['id'] for r in extras})==361,'unexpected extra IDs/count')
 pages=[];position_counts=collections.Counter();methods=collections.Counter();statuses=collections.Counter()
 for r in extras:
  ev=r.get('evidence');m.require(r.get('kind')=='secao_normativa' and r.get('code') is None and r.get('document_specific_adapter') is None and isinstance(ev,list) and len(ev)==1,'unexpected extra type/evidence')
  e=ev[0];m.require(e.get('source_id')==m.SOURCE and e.get('method')=='pymupdf-page-section' and type(e.get('page'))==int and bool(r.get('text','').strip()), 'unexpected extra provenance')
  pages.append(e['page']);methods[e['method']]+=1;statuses[r.get('technical_validation_status')]+=1
  pos=r.get('positions');m.require(isinstance(pos,list),'positions not list');position_counts[str(len(pos))]+=1
 m.require(sorted(pages)==list(range(1,362)),'page set does not cover 1–361 exactly')
 m.require(statuses=={'source_locator_available_documentary_validation_pending':361},'unexpected review status')
 pos_one=[{'id':r['id'],'page':r['evidence'][0]['page'],'positions':r['positions']} for r in extras if r['positions']]
 return {'schema':'pa-eca-extra-sections-v1','script_sha256':m.sha(Path(__file__).read_bytes()),'binding_script_sha256':m.sha(P.read_bytes()),
 'manifest_sha256':m.PINS[m.BASE],'sidecar_sha256':m.PINS[m.SIDECAR],'pdf_sha256':m.PINS[m.PDF],
 'count':len(extras),'unique_ids':len({r['id'] for r in extras}),'pages':{'min':min(pages),'max':max(pages),'count':len(set(pages)),'exact_sequence_1_to_361':True},
 'kind':'secao_normativa','code_present':0,'document_specific_adapter_present':0,'methods':dict(methods),'technical_status':dict(statuses),'position_counts':dict(position_counts),'nonempty_positions':pos_one,
 'extra_id_set_sha256':m.sha(('\n'.join(sorted(r['id'] for r in extras))+'\n').encode()),
 'limits':['Classifies selected ECA shards only, with no global absence/uniqueness proof.', 'Does not compare section text against PDF, prove curricular completeness, validate associations, or authorize deletion.', 'Generic page records are not evidence of integrated learning or source reconciliation.']}
if __name__=='__main__':
 import sys
 output=m.ROOT/'docs/evidence/source-audit-pa/eca-extra-sections-v2-20261105.json';data=(json.dumps(report(),ensure_ascii=False,indent=2)+'\n').encode()
 if sys.argv[1:]==['--verify']:m.require(output.read_bytes()==data,'report drift');print(m.sha(data))
 elif not sys.argv[1:]:
  with output.open('xb') as f:f.write(data)
  print(m.sha(data))
 else:raise SystemExit('usage: script [--verify]')
