#!/usr/bin/env python3
"""Build a small SC EI draft from pinned ECA shard and reviewed PDF clips."""
from pathlib import Path
import gzip,json,re,unicodedata
import fitz
from sc_ei_typography_delta import BASE_SHA, PROPOSAL_SHA, build_patch, canonical, digest
from validate_artifact import validators
ROOT=Path(__file__).resolve().parents[4]
DIR=Path(__file__).resolve().parent
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF=ROOT/'data/raw/SC/sc-cb-eief-2019-atual.pdf'
PDF_SHA='21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c'
PROPOSAL=DIR/'typography-proposal.json'
def compact(t):return ' '.join(unicodedata.normalize('NFKC',re.sub(r'\u00ad\s*','',t)).split())
def main():
 mb=MANIFEST.read_bytes();pb=PROPOSAL.read_bytes();pdf=PDF.read_bytes()
 if digest(mb)!=BASE_SHA or digest(pb)!=PROPOSAL_SHA or digest(pdf)!=PDF_SHA:raise ValueError('input hash mismatch')
 m=json.loads(mb); parts=[p for p in m['parts'] if p.get('kind')=='items' and p['path'].endswith('/items-00053.jsonl.gz')]
 if len(parts)!=1:raise ValueError('shard manifest mismatch')
 p=parts[0];z=(ROOT/p['path']).read_bytes();raw=gzip.decompress(z)
 if digest(z)!=p['sha256'] or len(z)!=p['bytes'] or digest(raw)!=p['decoded_sha256'] or len(raw)!=p['decoded_bytes']:raise ValueError('shard mismatch')
 items=[json.loads(line) for line in raw.splitlines()]
 if len(items)!=p['records']:raise ValueError('count mismatch')
 doc=fitz.open(stream=pdf,filetype='pdf'); proposal=json.loads(pb)
 for row in proposal['proposals']:
  clip=doc[row['page']-1].get_text('text',clip=fitz.Rect(row['bbox'])).lstrip();prefix='('+row['code']+')'
  if not clip.startswith(prefix) or compact(clip[len(prefix):])!=row['proposed_text']:raise ValueError('source clip mismatch '+row['id'])
 delta=build_patch(items,pb);delta['script_sha256']=digest(Path(__file__).read_bytes());delta['module_sha256']=digest((ROOT/'pipeline/sc_ei_typography_delta.py').read_bytes());delta['pdf_sha256']=PDF_SHA;delta['shard_sha256']=p['sha256']
 # Reconstruct every postimage and enforce the actual Learning schema.
 byid={x['id']:x for x in items}; schema=validators(ROOT,m['schema_version'])['Learning']
 from sc_ei_typography_delta import apply_patch
 encoded=json.dumps(delta,ensure_ascii=False,indent=2).encode()+b'\n'
 after=apply_patch(items,encoded,expected_sha256=digest(encoded),base_id=m['id'],base_sha256=BASE_SHA)
 for item in after:
  if item['id'] in {r['item_id'] for r in delta['patch']}:schema.validate(item)
 out=DIR/'text-delta-draft-v2.json'
 with out.open('xb') as stream:stream.write(encoded)
 print(json.dumps({'path':str(out.relative_to(ROOT)),'sha256':digest(encoded),'count':delta['count'],'pending':delta['pending_ids']},ensure_ascii=False))
if __name__=='__main__':main()
