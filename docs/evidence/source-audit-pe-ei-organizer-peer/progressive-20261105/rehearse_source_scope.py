#!/usr/bin/env python3
"""Read two fixed ECA shards and verify PE EI drafts; print result only.

This is not a receipt or a global/transactional proof. The caller must register
an appropriate run and coordinate resources before invoking it.
"""
import gzip, json
from pathlib import Path
from pe_ei_position_update import SOURCE, BASE, BASE_SHA, apply_position_delta, canonical, sha
from pe_ei_receipt_scope import BASE_PATH, DELTA_PATH, DELTA_SHA, BINDING_PATH, BINDING_SHA, bind_drafts

ROOT = Path(__file__).resolve().parents[4]

def rehearse():
    raw = (ROOT / BASE_PATH).read_bytes()
    if sha(raw) != BASE_SHA: raise ValueError('base hash')
    manifest = json.loads(raw)
    if manifest['id'] != BASE: raise ValueError('base ID')
    target = []; seen = set(); parts = []
    for number in (36, 37):
        matches = [p for p in manifest['parts'] if p['kind'] == 'items' and p['path'].endswith(f'/items-{number:05}.jsonl.gz')]
        if len(matches) != 1: raise ValueError('shard identity')
        part = matches[0]; compressed = (ROOT / part['path']).read_bytes(); decoded = gzip.decompress(compressed)
        if (len(compressed) != part['bytes'] or sha(compressed) != part['sha256']
            or len(decoded) != part['decoded_bytes'] or sha(decoded) != part['decoded_sha256']): raise ValueError('shard hash')
        rows = [json.loads(line) for line in decoded.splitlines()]
        if len(rows) != part['records']: raise ValueError('shard count')
        for item in rows:
            if item['id'] in seen: raise ValueError('duplicate ID')
            seen.add(item['id'])
            if item.get('source_id') == SOURCE: target.append(item)
        parts.append({'path':part['path'],'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256'],'records':part['records']})
    delta = (ROOT / DELTA_PATH).read_bytes(); binding = (ROOT / BINDING_PATH).read_bytes()
    if sha(delta) != DELTA_SHA or sha(binding) != BINDING_SHA: raise ValueError('input hash')
    updated = apply_position_delta(target, delta, expected_sha256=DELTA_SHA, base_id=BASE, base_sha256=BASE_SHA)
    sources = [s for s in manifest['sources'] if s.get('id') == SOURCE]
    if len(sources) != 1: raise ValueError('source identity')
    drafts = bind_drafts(json.loads(binding), updated, sources[0])
    diffs = [(a,b) for a,b in zip(target,updated) if canonical(a) != canonical(b)]
    if len(diffs) != 71 or len(target) != 187 or len(drafts) != 14: raise ValueError('unexpected counts')
    if not all({k for k in a.keys() | b.keys() if a.get(k) != b.get(k)} == {'positions','review_events'} for a,b in diffs): raise ValueError('unexpected field changed')
    return {'target_records':len(target),'changed':len(diffs),'unchanged':len(target)-len(diffs),'drafts':len(drafts),
            'before_sha256':sha(canonical(target)),'after_sha256':sha(canonical(updated)),'parts':parts}

if __name__ == '__main__': print(json.dumps(rehearse(), ensure_ascii=False, sort_keys=True))
