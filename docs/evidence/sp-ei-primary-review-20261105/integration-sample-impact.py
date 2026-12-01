#!/usr/bin/env python3
"""Read-only sample impact analysis against pinned common-base evidence."""
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FILES = {
    'manifest': ('data/bundles/common-base-20261105/snapshot.manifest.json', '03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'),
    'gate': ('docs/evidence/common-base-20261105/progressive-release-check.json', '134d7b7094d82b28a9262c5cf484e6ec5b0eaac84c8be2635c4b539b1ad80d3c'),
    'draft': ('docs/evidence/sp-ei-primary-review-20261105/position-delta-draft-v4.json', '841eee86cb3d47ae2bad5b584421b7776790bcc9afb0824830eee7bf62b4b642'),
}
loaded = {}
for key, (path, digest) in FILES.items():
    data = (ROOT / path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f'{key} pin mismatch')
    loaded[key] = json.loads(data)
samples = loaded['manifest']['verification']['samples']
by_item = collections.defaultdict(list)
for sample in samples:
    by_item[sample.get('item_id')].append(sample)
draft_ids = {row['item_id'] for row in loaded['draft']['items']}
errors = [e for e in loaded['gate']['errors'] if e.get('issue') == 'sample_position_unverified'
          and str(e.get('item_id', '')).startswith('ca:sp-')]
if any(len(by_item[e['item_id']]) != 1 for e in errors):
    raise ValueError('Position errors cannot be bound to a unique sample')
rows = [{'item_id': e['item_id'], 'source_id': by_item[e['item_id']][0]['source_id'],
         'stage': by_item[e['item_id']][0]['stage'], 'code': by_item[e['item_id']][0]['code'],
         'has_ei_draft': e['item_id'] in draft_ids} for e in errors]
result = {'inputs': {key: {'path': value[0], 'sha256': value[1]} for key, value in FILES.items()},
          'sp_position_errors': rows,
          'counts_by_stage': dict(collections.Counter(row['stage'] for row in rows)),
          'overlapping_ei_drafts': sum(row['has_ei_draft'] for row in rows),
          'uncovered_errors': sum(not row['has_ei_draft'] for row in rows),
          'limitations': ['Historical gate, not a new evaluation.', 'Overlap is not proof that draft resolves the error.',
                          'A new sample cannot silently remove or invalidate an old sample.']}
output = Path(__file__).with_name('integration-sample-impact.json')
with output.open('x', encoding='utf-8') as stream:
    json.dump(result, stream, ensure_ascii=False, indent=2)
    stream.write('\n')
