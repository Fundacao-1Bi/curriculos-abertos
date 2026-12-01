#!/usr/bin/env python3
"""Prepare a one-item draft against the pinned shard, without publishing."""
import gzip
import json
from pathlib import Path

from sc_ei_glyph_delta import build_glyph_delta
from sc_ei_typography_delta import BASE_SHA, digest
from validate_artifact import validators

ROOT=Path(__file__).resolve().parents[4]
HERE=Path(__file__).resolve().parent
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'

def main():
    mb=MANIFEST.read_bytes()
    if digest(mb)!=BASE_SHA: raise ValueError('manifest mismatch')
    manifest=json.loads(mb)
    parts=[p for p in manifest['parts'] if p.get('kind')=='items' and p['path'].endswith('/items-00053.jsonl.gz')]
    if len(parts)!=1: raise ValueError('shard identity mismatch')
    part=parts[0]; compressed=(ROOT/part['path']).read_bytes(); raw=gzip.decompress(compressed)
    if (digest(compressed)!=part['sha256'] or len(compressed)!=part['bytes'] or digest(raw)!=part['decoded_sha256']
            or len(raw)!=part['decoded_bytes']): raise ValueError('shard content mismatch')
    items=[json.loads(line) for line in raw.splitlines()]
    if len(items)!=part['records']: raise ValueError('shard count mismatch')
    result,post=build_glyph_delta(items,(HERE/'typography-proposal.json').read_bytes(),
                                  (HERE/'ei01cg02-p142-glyph-review-20261105.json').read_bytes())
    validators(ROOT,manifest['schema_version'])['Learning'].validate(post)
    result.update({'pdf_sha256':'21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c',
                   'shard_sha256':part['sha256'],'script_sha256':digest(Path(__file__).read_bytes()),
                   'module_sha256':digest((ROOT/'pipeline/sc_ei_glyph_delta.py').read_bytes()),
                   'normalization_module_sha256':digest((ROOT/'pipeline/sc_ei_typography_delta.py').read_bytes())})
    encoded=json.dumps(result,ensure_ascii=False,indent=2).encode()+b'\n'
    output=HERE/'glyph-delta-draft-v2-20261105.json'
    with output.open('xb') as stream: stream.write(encoded)
    print(json.dumps({'path':str(output.relative_to(ROOT)),'sha256':digest(encoded),'count':1}))

if __name__=='__main__': main()
