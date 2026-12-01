#!/usr/bin/env python3
"""Compare receipt Source metadata with its pinned immutable ECA manifest.

This is a read-only, manifest-level check. It does not establish database
contents, item or relation preservation, publication readiness, or provenance.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
RECEIPT = ROOT / 'var/jobs/qa-reviewed-to-5786c22f-a626-44af-998d-3658d61f593c/receipt-workspace/data/bundles/ca-d2a1fc87d28b8caf2440.manifest.json'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
RECEIPT_SHA = '3106833d7037a61ec89ae25041bd50fb284fcd4e1d373e4ba5e687d9dfa88173'
TARGET = 'to-dct-ei'


def load_pinned(path: Path, expected: str) -> dict:
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != expected:
        raise ValueError(f'Pinned artifact changed: {path}')
    return json.loads(content)


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def unique_sources(artifact: dict) -> dict:
    rows = artifact['sources']
    result = {row['id']: row for row in rows}
    if len(result) != len(rows):
        raise ValueError('Duplicate source IDs')
    return result


def main() -> None:
    base, receipt = load_pinned(BASE, BASE_SHA), load_pinned(RECEIPT, RECEIPT_SHA)
    if (receipt.get('base_publication') != base.get('id')
            or receipt.get('base_publication_sha256') != BASE_SHA
            or receipt.get('base_artifact_sha256') != BASE_SHA
            or receipt.get('target_source_ids') != [TARGET]):
        raise ValueError('Receipt/base identity does not match')
    sources, supplied = unique_sources(base), unique_sources(receipt)
    national = sorted(source_id for source_id, source in sources.items() if source.get('uf') == 'BR')
    if (sorted(receipt.get('context_source_ids', [])) != national
            or sorted(supplied) != sorted([TARGET, *national])):
        raise ValueError('Receipt source inventory is not the target plus exact national context')
    result = []
    for source_id in sorted(supplied):
        if source_id not in sources or canonical(supplied[source_id]) != canonical(sources[source_id]):
            raise ValueError(f'Source metadata differs: {source_id}')
        result.append({'source_id': source_id,
                       'canonical_sha256': hashlib.sha256(canonical(supplied[source_id])).hexdigest()})
    print(json.dumps({'base_sha256': BASE_SHA, 'receipt_sha256': RECEIPT_SHA,
                      'base_publication': base['id'], 'receipt_publication': receipt['id'],
                      'checked_sources': result,
                      'scope': 'Pinned manifest Source metadata only; no database, item, relation or release claim.'},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
