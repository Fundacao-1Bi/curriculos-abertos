#!/usr/bin/env python3
"""Check historic SP EI/EF primary census against an immutable ECA snapshot.

Streams item shards; does not modify publication or regenerate the census.
"""
import collections, gzip, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = Path('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json')
RECEIPT = Path('var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/sp-curriculo-eief-isbn.json')
SOURCE = 'sp-curriculo-eief-isbn'
EXPECTED_MANIFEST = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'

def digest(path):
    h = hashlib.sha256()
    with (ROOT / path).open('rb') as f:
        for data in iter(lambda: f.read(1048576), b''): h.update(data)
    return h.hexdigest()

def main():
    manifest = json.loads((ROOT / MANIFEST).read_text())
    receipt = json.loads((ROOT / RECEIPT).read_text())
    errors = []
    def require(condition, error):
        if not condition: errors.append(error)
    manifest_sha = digest(MANIFEST)
    require(manifest_sha == EXPECTED_MANIFEST, 'manifest_hash_mismatch')
    source = next((s for s in manifest['sources'] if s['id'] == SOURCE), {})
    require(source.get('sha256') == receipt['artifact_sha256'], 'source_receipt_hash_mismatch')
    require(bool(source.get('local_path')) and digest(source['local_path']) == receipt['artifact_sha256'], 'primary_pdf_hash_mismatch')
    require(receipt['v2_gate_result']['whole_source_reconciled'] is True and not receipt['v2_gate_result']['issues'], 'historic_whole_source_not_passed')
    units = receipt['document_inventory']['units']
    required = receipt['document_inventory']['required_parts']
    require(len(set(required)) == len(required) and set(required) == {u['part'] for u in units}, 'inventory_parts_mismatch')
    checks = {}
    census_files = {}
    for u in units:
        denom = u['denominator']
        require(denom['expected_count'] == u['expected_record_count'] == len(u['item_checks']), 'count_mismatch:' + u['unit_id'])
        p, expected = denom['source_inventory_path'], denom['source_inventory_sha256']
        if p not in census_files: census_files[p] = {'expected': expected, 'actual': digest(p)}
        require(census_files[p]['actual'] == expected, 'census_hash_mismatch:' + u['unit_id'])
        for check in u['item_checks']:
            require(check['item_id'] not in checks, 'repeated_item:' + check['item_id'])
            checks[check['item_id']] = check['text_sha256']
    found, duplicates = {}, []
    parts = [p for p in manifest['parts'] if p['kind'] == 'items']
    for part in parts:
        require(digest(part['path']) == part['sha256'], 'shard_hash_mismatch:' + part['path'])
        with gzip.open(ROOT / part['path'], 'rt', encoding='utf-8') as stream:
            for line in stream:
                item = json.loads(line)
                if item.get('source_id') != SOURCE: continue
                item_id = item['id']
                if item_id in found: duplicates.append(item_id)
                found[item_id] = hashlib.sha256(item['text'].encode()).hexdigest()
    missing = sorted(set(checks)-set(found)); extra = sorted(set(found)-set(checks))
    changed = sorted(k for k in checks.keys() & found.keys() if checks[k] != found[k])
    require(not missing, 'receipt_items_missing'); require(not extra, 'snapshot_items_not_in_receipt')
    require(not changed, 'item_text_hash_mismatch'); require(not duplicates, 'duplicate_item_id')
    result = {'source_id': SOURCE, 'source_sha256': receipt['artifact_sha256'], 'publication': manifest['id'],
              'manifest_path': str(MANIFEST), 'manifest_sha256': manifest_sha,
              'receipt_path': str(RECEIPT), 'receipt_sha256': digest(RECEIPT),
              'census_files': census_files, 'required_parts': required,
              'units': len(units), 'units_by_role': dict(collections.Counter(u['role'] for u in units)),
              'receipt_item_count': len(checks), 'snapshot_source_item_count': len(found),
              'item_shards_checked': len(parts), 'missing_ids': missing, 'extra_ids': extra,
              'text_hash_mismatches': changed, 'duplicate_ids': duplicates, 'errors': errors, 'passed': not errors,
              'limits': ['This rechecks historical documentary receipt and exact source item/text binding; it is not a new visual or pedagogical review.', 'It does not verify progressive coverage, current applicability, product journeys, other sources or other UFs.', 'Receipt document units include context and structural records as well as learning; no unit count is presented as a learning count.']}
    output = Path(__file__).with_name('report.json')
    if output.exists(): raise SystemExit('report already exists; do not overwrite evidence')
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k:result[k] for k in ('passed','publication','units','receipt_item_count','snapshot_source_item_count','item_shards_checked','errors')}, ensure_ascii=False))
    raise SystemExit(0 if result['passed'] else 1)

if __name__ == '__main__': main()
