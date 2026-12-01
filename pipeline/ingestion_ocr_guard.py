"""Verify AM component objectives from transaction input before global ingestion.

The caller supplies the exact source and raw item payloads read from its private
transaction. No bundle, cache, manifest, or database is written here. Existing
AM area skills and every other source are outside this deliberately scoped rule.
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from pathlib import Path

from progressive_ocr import verify_derived_ocr

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'am-rca-em'
METHOD = 'existing-ocr-spatial-derivation-with-independent-primary-raster-review'
KEY_PREFIX = 'am-em-p176-'
MAX_INPUT = 16 * 1024 * 1024


def requires_review(item):
    if item.get('source_id') != SOURCE:
        return False
    key = item.get('structural_key') or ''
    item_id = item.get('id') or ''
    evidence = item.get('evidence') or []
    return (isinstance(key, str) and key.startswith(KEY_PREFIX)
            or isinstance(item_id, str) and item_id.startswith(f'ca:{SOURCE}:section:{KEY_PREFIX}')
            or any(isinstance(e, dict) and e.get('method') == METHOD for e in evidence))


def verify_transaction_payload(payload, root=ROOT):
    if not isinstance(payload, dict) or not isinstance(payload.get('source'), dict) or not isinstance(payload.get('items'), list):
        raise ValueError('Malformed OCR validation input')
    source = payload['source']
    if source.get('id') != SOURCE:
        raise ValueError('Incorrect OCR source')
    root = Path(root).resolve()
    seen = set()
    checked = []
    batches = {}
    changed_count = 0
    for row in payload['items']:
        if not isinstance(row, dict) or type(row.get('changed')) is not bool:
            raise ValueError('Missing transaction comparison to pinned base')
        item = row.get('payload')
        if not isinstance(item, dict) or item.get('source_id') != SOURCE:
            raise ValueError('Unexpected source in transaction rows')
        item_id = item.get('id')
        if not isinstance(item_id, str) or not item_id or item_id in seen:
            raise ValueError('Missing or duplicated transaction item ID')
        seen.add(item_id)
        if row['changed']:
            changed_count += 1
        if not row['changed'] and not requires_review(item):
            continue
        evidence = item.get('evidence')
        if (item.get('kind') != 'objetivo_aprendizagem'
                or not isinstance(item.get('structural_key'), str)
                or item_id != f"ca:{SOURCE}:section:{item['structural_key']}"
                or not isinstance(evidence, list) or len(evidence) != 1
                or not isinstance(evidence[0], dict) or evidence[0].get('method') != METHOD
                or not evidence[0].get('ocr_reference_path') or not evidence[0].get('geometry_review_path')
                or not verify_derived_ocr(root, item, source, evidence[0])):
            raise ValueError('AM OCR objective lacks verified geometry, provenance or independent review: ' + item_id)
        checked.append(item_id)
        review_key = (evidence[0]['geometry_review_path'], evidence[0]['geometry_review_sha256'])
        batches.setdefault(review_key, set()).add(item_id)
    for (relative, pin), actual_ids in batches.items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError('Invalid visual batch attestation')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != pin:
            raise ValueError('Visual batch attestation hash mismatch')
        review = json.loads(data)
        entries = review.get('items')
        if not isinstance(entries, list) or not entries:
            raise ValueError('Empty visual batch attestation')
        expected = [entry.get('item_id') for entry in entries if isinstance(entry, dict)]
        if len(expected) != len(entries) or len(set(expected)) != len(expected) or set(expected) != actual_ids:
            raise ValueError('Reviewed visual batch is incomplete or ambiguous')
    return {'checked_item_ids': sorted(checked), 'checked_count': len(checked), 'source_item_count': len(seen),
            'changed_count': changed_count}


def main():
    raw = sys.stdin.buffer.read(MAX_INPUT + 1)
    if len(raw) > MAX_INPUT:
        raise ValueError('OCR validation input exceeds bound')
    result = verify_transaction_payload(json.loads(raw))
    result['input_sha256'] = hashlib.sha256(raw).hexdigest()
    import pymupdf
    result['runtime'] = {'python': platform.python_version(), 'pymupdf': pymupdf.__version__}
    print(json.dumps(result, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
