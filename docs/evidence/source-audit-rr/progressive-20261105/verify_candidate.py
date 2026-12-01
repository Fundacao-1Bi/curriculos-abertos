#!/usr/bin/env python3
"""Bounded RR-EI diagnostic against the immutable ECA artifact; no mutation.

This does not refresh the stale extraction cache, create a source receipt or
approve an entire UF. Outputs are a small JSON report written by the caller.
"""
import collections
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
import ingest
from validate_artifact import validators

SOURCE = 'rr-dcr-ei-ef'
PDF_SHA = 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
SIDECAR_SHA = '98992856b485be462bac63fdaaf071c8c375d7584f8a01cadab70bedcc60a206'
CENSUS_SHA = '5836ec0180b589ee5bca242890af43db4cc79d49b4292f2b92e7c8987f4d4544'
REVIEW_SHA = '0b6393d9c4d51de12a553945002804f8a778f8eb156de726fa0e0b58652c896d'
CACHE_SHA = '83bb0cf2a7ec9ea816eae7784f9b1b68aebeb3722df8f9b986b5157d4067b7b2'
ECA = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
ECA_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
LATEST_SHA = 'dfc9e7b208d2dc0a814d3484900baf6b3f7937ffe514539c9370fb52be1881bd'


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def pin(relative, sha):
    path = (ROOT / relative).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file() or digest(path) != sha:
        raise ValueError('missing or changed pinned input: ' + relative)
    return path


def main():
    source = next(s for s in ingest.load_sources() if s['id'] == SOURCE)
    pdf = pin(source['local_path'], PDF_SHA)
    sidecar = pin(source['uncoded_items_path'], SIDECAR_SHA)
    census = pin('docs/evidence/source-audit-rr/independent-source-census-page-grid.json', CENSUS_SHA)
    review = pin('docs/evidence/source-audit-rr/independent-final-summary.json', REVIEW_SHA)
    cache = pin('data/extracted/' + PDF_SHA + '-page-cell-v1.5.0.json', CACHE_SHA)
    manifest_path = pin(ECA, ECA_SHA)
    pin('data/bundles/latest.json', LATEST_SHA)
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('id') != 'ca-update-eca79f490623fc39addc954989d5e83f':
        raise ValueError('unexpected ECA identity')
    prior = json.loads(review.read_text())
    if prior.get('failed_checks') != 0 or prior.get('candidate_sha256') != SIDECAR_SHA:
        raise ValueError('independent source review invalid')
    independent = json.loads(census.read_text())
    if independent.get('artifact_sha256') != PDF_SHA or independent['counts']['objective_anchors'] != 90:
        raise ValueError('independent denominator mismatch')
    extracted = json.loads(cache.read_text())
    failures = []
    items = ingest.source_uncoded_items([source], {SOURCE: extracted}, failures)
    items = ingest.finalize_items(items, [source])
    by_id = {item['id']: item for item in items}
    kinds = collections.Counter(item['kind'] for item in items)
    if failures or len(items) != 346 or len(by_id) != 346 or kinds['objetivo_aprendizagem'] != 90:
        raise ValueError('sidecar processing failed or count changed')
    schema = validators(ROOT, manifest['schema_version'])['Learning']
    for item in items:
        schema.validate(item)
    expected_ids = set(by_id)
    base = {}
    collisions = []
    count = 0
    collection = hashlib.sha256()
    for part in manifest['parts']:
        if part['kind'] != 'items':
            continue
        path = (ROOT / part['path']).resolve()
        if not path.is_relative_to(ROOT / 'data/bundles') or digest(path) != part['sha256'] or path.stat().st_size != part['bytes']:
            raise ValueError('shard compressed identity mismatch')
        h = hashlib.sha256(); n = size = 0
        with gzip.open(path, 'rb') as stream:
            for line in stream:
                h.update(line); collection.update(line); n += 1; size += len(line)
                row = json.loads(line)
                if row.get('source_id') == SOURCE:
                    count += 1
                if row.get('id') in expected_ids:
                    if row.get('source_id') != SOURCE or row['id'] in base:
                        collisions.append(row['id'])
                    base[row['id']] = row
        if (h.hexdigest() != part['decoded_sha256'] or n != part['records'] or size != part['decoded_bytes']):
            raise ValueError('shard decoded identity mismatch')
    if collection.hexdigest() != manifest['content_identity']['items_jsonl_sha256']:
        raise ValueError('collection identity mismatch')
    fields = ('id', 'source_id', 'uf', 'kind', 'code', 'text', 'positions', 'evidence', 'parent_id')
    diff = collections.Counter()
    for item_id, row in base.items():
        for field in fields:
            if row.get(field) != by_id[item_id].get(field):
                diff[field] += 1
    summary = collections.Counter((item['positions'][0].get('component'), item['positions'][0].get('age_group'))
                                  for item in items if item['kind'] == 'objetivo_aprendizagem')
    report = {'source_id': SOURCE, 'artifact_sha256': PDF_SHA, 'sidecar_sha256': SIDECAR_SHA,
              'census_sha256': CENSUS_SHA, 'review_sha256': REVIEW_SHA, 'cache_sha256': CACHE_SHA,
              'cache_config_sha256': extracted.get('extraction_config_sha256'),
              'current_config_sha256': ingest.extraction_config_hash(source),
              'base_publication': manifest['id'], 'base_manifest_sha256': ECA_SHA,
              'sidecar_count': len(items), 'objective_count': kinds['objetivo_aprendizagem'],
              'kinds': dict(kinds), 'expected_ids_found_in_eca': len(base),
              'expected_ids_missing_from_eca': len(expected_ids - set(base)), 'eca_source_item_count': count,
              'collisions': collisions, 'field_differences_for_shared_ids': dict(diff),
              'objective_field_age_counts': [{'field': f, 'age_group': a, 'count': n} for (f, a), n in sorted(summary.items())],
              'schema_and_source_loader_passed': True, 'shard_and_collection_hashes_passed': True,
              'limits': ['No candidate, receipt, active cache or publication is written.',
                         'The cache is stale and this diagnostic does not authorize rebinding it.',
                         'Historical independent audit is automated, not human pedagogical review.',
                         'Samples, hierarchy, relations, source applicability and national acceptance need separate proof.']}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
