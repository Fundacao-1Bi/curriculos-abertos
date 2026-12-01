#!/usr/bin/env python3
"""One-shard DF split diagnostic, no candidate, receipt, database or national scan."""
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
import df_ei_split_scope as split
from jsonschema import Draft202012Validator

MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
HERE = Path(__file__).resolve().parent
OUTPUT = ROOT / 'var/jobs/df-ei-active-samples-20261105/report.json'
def sha(b): return hashlib.sha256(b).hexdigest()
def main():
    raw = MANIFEST.read_bytes()
    if sha(raw) != split.BASE_SHA or OUTPUT.exists(): raise ValueError('manifest mismatch or report already exists')
    manifest = json.loads(raw)
    part = next(p for p in manifest['parts'] if p['kind'] == 'items' and p['path'].endswith('/items-00012.jsonl.gz'))
    compressed = (ROOT / part['path']).read_bytes()
    if len(compressed) != part['bytes'] or sha(compressed) != part['sha256']: raise ValueError('compressed mismatch')
    decoded = gzip.decompress(compressed)
    if len(decoded) != part['decoded_bytes'] or sha(decoded) != part['decoded_sha256']: raise ValueError('decoded mismatch')
    rows = [json.loads(line) for line in decoded.splitlines()]
    if len(rows) != part['records']: raise ValueError('count mismatch')
    items = [r for r in rows if r.get('source_id') == split.SOURCE]
    target = next(s for s in manifest['sources'] if s['id'] == split.SOURCE)
    context = next(s for s in manifest['sources'] if s.get('uf') == 'BR')
    samples = [s for s in manifest['verification']['samples'] if s.get('source_id') == split.SOURCE]
    scope = {'base_manifest_sha256': split.BASE_SHA, 'sources': [target, context],
             'target_source_ids':[split.SOURCE], 'context_source_ids':[context['id']],
             'items':items, 'relations':[], 'samples':samples}
    result = split.prepare_df_ei_split(scope,
        (HERE / 'page100-split-delta-draft-v2-20261105.json').read_bytes(),
        (HERE / 'page100-sample-reanchoring-plan-20261105.json').read_bytes(),
        (HERE / 'sample-binding.json').read_bytes(), {r['id'] for r in rows})
    schema_path = ROOT / manifest['schema_path']
    schema_raw = schema_path.read_bytes()
    if sha(schema_raw) != manifest['schema_sha256']: raise ValueError('schema mismatch')
    schema = json.loads(schema_raw)
    validator = Draft202012Validator({'$schema':schema['$schema'], '$ref':'#/$defs/Learning', '$defs':schema['$defs']})
    for item in result['scope']['items']:
        if item['id'] in (split.OLD, split.NEW): validator.validate(item)
    report = {'kind':'df-ei-one-shard-active-sample-diagnostic-not-receipt',
        'base_manifest_sha256':split.BASE_SHA, 'part':part['path'], 'part_sha256':part['sha256'],
        'df_items_before':len(items), 'df_items_after':len(result['scope']['items']),
        'active_df_samples_before':len(samples), 'active_df_samples_retained_for_revalidation':len(result['scope']['samples']),
        'active_df_samples_invalidated':len(result['invalidated_active_samples']),
        'review_drafts_retained':len(result['retained_review_drafts']),
        'review_draft_invalidated':result['invalidated_review_draft']['item_id'],
        'postimage_sha256':[split.sha(split.canonical(i)) for i in result['scope']['items'] if i['id'] in (split.OLD,split.NEW)],
        'schema_sha256':sha(schema_raw),
        'limitations':['Only one shard; global identity inventory and affected relations are not authenticated here.',
                       'National source metadata is present without its items; relations are deliberately empty.',
                       'Active samples are counted and retained for revalidation, not approved.',
                       'The 45 reviewed drafts are not the active samples of the immutable manifest.',
                       'No receipt, candidate, database, promotion or national acceptance.']}
    OUTPUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'report':str(OUTPUT.relative_to(ROOT)),'sha256':sha(OUTPUT.read_bytes()),**{k:v for k,v in report.items() if k.startswith('active_')}}))
if __name__ == '__main__': main()
