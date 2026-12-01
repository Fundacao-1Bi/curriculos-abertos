#!/usr/bin/env python3
"""Prove ca41 -> ECA preservation and stage bounded immutable source preimages.

This only reads publications, never extracts, updates receipts or publishes.
Number comparisons use exact decimal values and distinguish booleans.
"""
import argparse
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CA41 = 'data/bundles/ca-41c0553542d47d558786.manifest.json'
ECA = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PINS = {CA41: '23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850',
        ECA: 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'}


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def exact(value):
    if isinstance(value, bool): return ['boolean', value]
    if value is None: return ['null']
    if isinstance(value, (int, Decimal)):
        number = Decimal(value)
        if not number.is_finite(): raise ValueError('Nonfinite JSON number')
        # Decimal.normalize() uses the ambient precision and can round a long
        # literal. Normalize its tuple directly, without any arithmetic.
        sign, digits, exponent = number.as_tuple()
        digits = list(digits)
        while digits and digits[-1] == 0:
            digits.pop(); exponent += 1
        return ['number', sign if digits else 0, digits, exponent if digits else 0]
    if isinstance(value, str): return ['string', value]
    if isinstance(value, list): return ['array', [exact(v) for v in value]]
    if isinstance(value, dict): return ['object', [[k, exact(value[k])] for k in sorted(value)]]
    raise TypeError(type(value))


def digest(value):
    return hashlib.sha256(json.dumps(exact(value), ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def records(manifest):
    for part in manifest['parts']:
        path = (ROOT / part['path']).resolve()
        assert path.is_relative_to(ROOT) and sha(path) == part['sha256'], path
        assert path.stat().st_size == part['bytes'], path
        decoded = hashlib.sha256(); size = count = 0
        with gzip.open(path, 'rb') as stream:
            for line in stream:
                decoded.update(line); size += len(line); count += 1
                yield part['kind'], line, json.loads(line, parse_float=Decimal)
        assert (decoded.hexdigest(), size, count) == (part['decoded_sha256'], part['decoded_bytes'], part['records']), path


def main():
    p = argparse.ArgumentParser(); p.add_argument('--run-dir', required=True)
    args = p.parse_args(); out = (ROOT / args.run_dir).resolve()
    assert out.is_relative_to(ROOT) and out.is_dir()
    target_dir = out / 'source-baselines'; target_dir.mkdir(exist_ok=False)
    selected = {'to-dct-ei', 'ro-matrizes-2025', 'ro-matrizes-2026', 'ro-eletivas-2026',
                'ro-rcem-2022', 'ro-educacao-digital-2026', 'ro-rcro-ef'}
    manifests = {}
    for name, pin in PINS.items():
        assert sha(ROOT / name) == pin, name
        manifests[name] = json.loads((ROOT / name).read_bytes())
    old = {}; eca_ids = {}; old_sources = {}; counts = Counter(); source_hashes = {}
    for kind, line, obj in records(manifests[CA41]):
        key = (kind, obj['id']); assert key not in old
        old[key] = digest(obj)
        if kind == 'items': old_sources[obj['id']] = obj['source_id']
    differences = []; removed = []; inserted = []; streams = {}
    for kind, line, obj in records(manifests[ECA]):
        key = (kind, obj['id']); assert key not in eca_ids
        eca_ids[key] = digest(obj)
        if key not in old: inserted.append({'kind': kind, 'id': obj['id']})
        elif old[key] != eca_ids[key]:
            if kind == 'items': target = obj['source_id'].startswith('sp-')
            else: target = any(old_sources.get(m['item_id'], '').startswith('sp-') for m in obj.get('members', []))
            differences.append({'kind': kind, 'id': obj['id'], 'within_sp': target})
        if kind == 'items':
            sid = obj['source_id']; counts[sid] += 1
            source_hashes.setdefault(sid, hashlib.sha256()).update(line)
            if sid in selected or sid.startswith('sp-'):
                if sid not in streams: streams[sid] = (target_dir / (sid + '.jsonl')).open('xb')
                streams[sid].write(line)
    for stream in streams.values(): stream.close()
    for key in old.keys() - eca_ids.keys():
        removed.append({'kind': key[0], 'id': key[1], 'within_sp': old_sources.get(key[1], '').startswith('sp-')})
    report = {'base': {'path': CA41, 'sha256': PINS[CA41]}, 'successor': {'path': ECA, 'sha256': PINS[ECA]},
              'method': 'All compressed and decoded checksums; per-ID exact JSON values; Decimal numbers and distinct booleans',
              'changes': differences, 'removed': removed, 'inserted': inserted,
              'outside_sp_preserved': not any(not d['within_sp'] for d in differences + removed) and not inserted,
              'record_counts': dict(Counter(k[0] for k in eca_ids)),
              'source_preimages': {sid: {'count': counts[sid], 'jsonl_sha256': source_hashes[sid].hexdigest(),
                                       'path': str((target_dir / (sid + '.jsonl')).relative_to(ROOT)) if sid in streams else None}
                                  for sid in sorted(counts)}}
    report_path = out / 'ca41-eca-lineage.json'
    with report_path.open('x') as f: json.dump(report, f, ensure_ascii=False, indent=2); f.write('\n')
    print(json.dumps({'report': str(report_path.relative_to(ROOT)), 'outside_sp_preserved': report['outside_sp_preserved'],
                      'changes': len(differences), 'removed': len(removed), 'inserted': len(inserted), 'staged_sources': len(streams)}))
    return 0 if report['outside_sp_preserved'] else 1


if __name__ == '__main__': raise SystemExit(main())
