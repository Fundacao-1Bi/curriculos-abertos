"""Apply a pinned census-only private overlay to the current inventory.

The overlay cannot change source roles, scope declarations, or artifact hashes.
Both inventory preimages and the candidate's actual census are checked. It is
an evaluation input, not an approval of the documentary evidence.
"""
import copy
import hashlib
import json
import re
from pathlib import Path


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate overlay JSON key')
        result[key] = value
    return result


def apply_overlay(root, path, expected_sha256, inventory, candidate):
    root = Path(root).resolve(strict=True)
    path = Path(path).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError('Inventory overlay must be a file inside the project')
    if not isinstance(expected_sha256, str) or not re.fullmatch(r'[a-f0-9]{64}', expected_sha256):
        raise ValueError('Inventory overlay SHA-256 required')
    data = path.read_bytes()
    if len(data) > 16 * 1024 * 1024 or _sha(data) != expected_sha256:
        raise ValueError('Inventory overlay size or hash mismatch')
    overlay = json.loads(data, object_pairs_hook=_unique_pairs,
                         parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid number')))
    if not isinstance(overlay, dict) or set(overlay) != {'version', 'inventory_sha256', 'sources'} or overlay['version'] != 'progressive-census-inventory-overlay/1':
        raise ValueError('Invalid inventory overlay')
    if overlay['inventory_sha256'] != _sha(_canonical(inventory)):
        raise ValueError('Inventory preimage mismatch')
    if not isinstance(overlay['sources'], list) or not overlay['sources']:
        raise ValueError('Inventory overlay sources required')
    result = copy.deepcopy(inventory)
    current = {s['id']: s for s in result}
    published_list = candidate.get('sources', [])
    published = {s['id']: s for s in published_list}
    if len(current) != len(result) or len(published) != len(published_list):
        raise ValueError('Duplicate source identity')
    seen = set()
    for entry in overlay['sources']:
        if not isinstance(entry, dict) or set(entry) != {'source_id', 'source_preimage_sha256', 'progressive_census'}:
            raise ValueError('Invalid census overlay source')
        sid = entry['source_id']
        if not isinstance(sid, str) or sid in seen or sid not in current or sid not in published:
            raise ValueError('Unknown or duplicate census overlay source')
        seen.add(sid)
        old, actual = current[sid], published[sid]
        census = entry['progressive_census']
        if (_sha(_canonical(old)) != entry['source_preimage_sha256'] or old.get('uf') != actual.get('uf')
                or not isinstance(old.get('sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', old['sha256'])
                or old.get('sha256') != actual.get('sha256') or not isinstance(census, list) or not census
                or _canonical(actual.get('progressive_census')) != _canonical(census)):
            raise ValueError('Inventory source or candidate census binding mismatch')
        old['progressive_census'] = copy.deepcopy(census)
    return result, {'path': str(path.relative_to(root)), 'sha256': expected_sha256,
                    'inventory_sha256': overlay['inventory_sha256'], 'source_ids': sorted(seen)}
