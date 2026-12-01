#!/usr/bin/env python3
"""Build a review-only two-unit proposal; never writes an ingestible bundle."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
OUTPUT = ROOT / 'docs/evidence/source-audit-df/progressive-ei-20261105/page100-split-proposal-20261105.json'
MID = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
OLD_ID = 'ca:df-cm-ei-2018:ae98ad1d10b9dd8a5702'
OLD_HASH = '3ccf6e0be029204d17f1d940517f233549dd80b5f9ad412586c0cbd17457f321'
S1 = 'Observar e explorar a paisagem do entorno da instituição de Educação Infantil.'
S2 = 'Desenvolver atitudes de manutenção dos espaços públicos, privados, coletivos e do meio ambiente.'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    manifest_bytes = MANIFEST.read_bytes()
    if digest(manifest_bytes) != MID or OUTPUT.exists():
        raise SystemExit('Manifest mismatch or immutable report already exists')
    manifest = json.loads(manifest_bytes)
    part = next(p for p in manifest['parts'] if p['kind'] == 'items' and p['path'].endswith('/items-00012.jsonl.gz'))
    compressed = (ROOT / part['path']).read_bytes()
    if digest(compressed) != part['sha256'] or len(compressed) != part['bytes']:
        raise SystemExit('Shard mismatch')
    found = [row for line in gzip.decompress(compressed).splitlines() if (row := json.loads(line))['id'] == OLD_ID]
    if len(found) != 1:
        raise SystemExit('Preimage missing or duplicate in shard')
    item = found[0]
    canonical = json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if digest(canonical) != OLD_HASH or item['text'] != S1 + ' ' + S2:
        raise SystemExit('Preimage changed')
    locator = 'df-objective-column:2/row:9-unmarked'
    new_id = 'ca:df-cm-ei-2018:' + digest(f'df-cm-ei-2018|100|{locator}|uncoded'.encode())[:20]
    output = {'schema': 'df-ei-page100-split-review-proposal/1', 'status': 'proposal_not_ingestible',
              'manifest_sha256': MID, 'shard_sha256': part['sha256'], 'preimage_id': OLD_ID,
              'preimage_canonical_json_sha256': OLD_HASH, 'source_id': item['source_id'], 'uf': item['uf'],
              'source_pdf_sha256': 'c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a',
              'shared_parent_id': item['parent_id'], 'positions': item['positions'], 'page': 100,
              'units': [{'proposed_id': OLD_ID, 'locator': item['evidence'][0]['locator'], 'text': S1,
                         'bbox_approx': [552.606, 372.199, 767.108, 397.400], 'bullet_in_original': True},
                        {'proposed_id': new_id, 'locator': locator, 'text': S2,
                         'bbox_approx': [552.606, 401.718, 777.814, 426.918], 'bullet_in_original': False}],
              'required_before_integration': ['Revalidate PDF page, word geometry and exact bboxes against pinned PDF.',
                 'Audit references, item ID collisions, parents and relations against the complete actual base; do not infer absent references from this proposal.',
                 'Invalidate and re-anchor prior sample of changed item; maintain independent evidence and unchanged records outside target.',
                 'Apply via reviewed source update with deterministic IDs and separately validate hierarchy, schema, relations and coverage.',
                 'Adjudicate editorial intent and complete independent census; no SourceWhole, ready or release implied.']}
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'sha256': digest(OUTPUT.read_bytes()), 'proposed_id': new_id}))


if __name__ == '__main__':
    main()
