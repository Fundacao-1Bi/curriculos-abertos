"""Compare PE EI primary-census objectives against two pinned ECA shards.

This is a read-only diagnostic, not an update, receipt, or global duplicate audit.
The census is one printed objective cell (full text, printed code, field and age).
"""
import collections
import gzip
import hashlib
import json
import pathlib
import re

ROOT = pathlib.Path.cwd()
HERE = pathlib.Path(__file__).resolve().parent
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
CENSUS = ROOT / 'docs/evidence/source-audit-pe-ei-organizer-peer/primary-census.json'
SIDECAR = ROOT / 'data/manifests/uncoded/pe-ei-objectives-items.json'
PDF = ROOT / 'data/raw/PE/pe-curriculo-ei.pdf'
EXPECTED = {
    'manifest': 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
    'pdf': 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3',
    'sidecar': '3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def space(text):
    return re.sub(r'\s+', ' ', text).strip()


def main():
    pins = {name: digest(path.read_bytes()) for name, path in
            [('manifest', MANIFEST), ('pdf', PDF), ('sidecar', SIDECAR), ('census', CENSUS)]}
    assert all(pins[k] == v for k, v in EXPECTED.items()), 'immutable input changed'
    manifest, census, sidecar = (json.loads(p.read_text()) for p in (MANIFEST, CENSUS, SIDECAR))
    assert manifest['id'] == 'ca-update-eca79f490623fc39addc954989d5e83f'
    assert census['physical_objective_slots'] == 115 and census['artifact_sha256'] == pins['pdf']
    cells = {c['code']: c for c in census['cells']}
    goals = {r['code']: r for r in sidecar if r.get('kind') == 'objetivo_aprendizagem'}
    assert len(cells) == len(goals) == 115 and set(cells) == set(goals)
    for code, item in goals.items():
        cell = cells[code]
        assert item['source_id'] == 'pe-curriculo-ei' and item['artifact_sha256'] == pins['pdf']
        assert item['page'] == cell['page'] and space(item['text']) == space(cell['text'])
        assert item['parent_key'] == f"age-{cell['age_group_from_table_heading']:02}-field-{cell['field_from_printed_column'].lower()}"
    rows, shard_results = [], []
    for number in (36, 37):
        suffix = f'items-{number:05}.jsonl.gz'
        part = next(p for p in manifest['parts'] if p['path'].endswith(suffix))
        compressed = (ROOT / part['path']).read_bytes()
        assert len(compressed) == part['bytes'] and digest(compressed) == part['sha256']
        decoded = gzip.decompress(compressed)
        assert len(decoded) == part['decoded_bytes'] and digest(decoded) == part['decoded_sha256']
        parsed = [json.loads(line) for line in decoded.splitlines()]
        assert len(parsed) == part['records']
        rows.extend(r for r in parsed if r.get('source_id') == 'pe-curriculo-ei')
        shard_results.append({'path': part['path'], 'sha256': part['sha256'], 'records': len(parsed)})
    ids = [r['id'] for r in rows]
    assert len(ids) == len(set(ids))
    extracted = [r for r in rows if r.get('kind') == 'objetivo_aprendizagem']
    by_code = collections.defaultdict(list)
    for item in extracted:
        by_code[item.get('code')].append(item)
    results = []
    for code, reviewed in sorted(goals.items()):
        matches = by_code.get(code, [])
        same = [r for r in matches if space(r['text']) == space(reviewed['text'])]
        results.append({'code': code, 'sidecar_key': reviewed['key'], 'page': reviewed['page'],
                        'age_group': reviewed['positions'][0]['age_group'],
                        'component': reviewed['positions'][0]['component'],
                        'text_sha256': digest(reviewed['text'].encode()),
                        'matching_code_ids': [r['id'] for r in matches],
                        'matching_code_and_text_ids': [r['id'] for r in same],
                        'matched_current_positions': [r.get('positions') for r in same]})
    histogram = collections.Counter((len(r['matching_code_ids']), len(r['matching_code_and_text_ids'])) for r in results)
    report = {'status': 'diagnostic_not_receipt', 'publication': manifest['id'], 'pins': pins,
              'shards': shard_results, 'source_items_in_shards': len(rows),
              'current_learning_items_in_shards': len(extracted), 'census_objectives': len(goals),
              'outcomes_code_matches_then_code_text_matches': {f'{a}/{b}': n for (a,b),n in sorted(histogram.items())},
              'objectives': results,
              'limitations': ['Only shards 36 and 37 inspected; no proof no PE EI items exist in other shards.',
                              'Census is independent of candidate output but was not blind to expected counts.',
                              'Whitespace-only text comparison is not semantic, visual, or code equivalence.',
                              'Official distribution chain remains pending; no age enrichment, receipt or successor.']}
    out = HERE / 'eca-binding.json'
    with out.open('x') as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write('\n')
    print(json.dumps({'out': str(out.relative_to(ROOT)), 'sha256': digest(out.read_bytes()),
                      'source_items': len(rows), 'current_objectives': len(extracted),
                      'census': len(goals), 'outcomes': report['outcomes_code_matches_then_code_text_matches']}))


if __name__ == '__main__':
    main()
