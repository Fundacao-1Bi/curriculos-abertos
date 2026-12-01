#!/usr/bin/env python3
"""Stage the already guarded TO receipt for one private common-base composition."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'pipeline'))
from to_ei_delta_apply import apply_source

RECEIPT_ROOT = ROOT / 'var/jobs/qa-reviewed-to-5786c22f-a626-44af-998d-3658d61f593c/receipt-workspace'
RECEIPT = RECEIPT_ROOT / 'data/bundles/ca-d2a1fc87d28b8caf2440.manifest.json'
RECEIPT_SHA = '3106833d7037a61ec89ae25041bd50fb284fcd4e1d373e4ba5e687d9dfa88173'


def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(); p.add_argument('--run-dir', required=True); a = p.parse_args()
    run = ROOT / a.run_dir
    assert sha(RECEIPT) == RECEIPT_SHA
    receipt = json.loads(RECEIPT.read_bytes())
    assert receipt['target_source_ids'] == ['to-dct-ei']
    assert receipt['base_artifact_sha256'] == 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
    original = [json.loads(line) for line in (run / 'source-baselines/to-dct-ei.jsonl').read_bytes().splitlines()]
    delta_path = ROOT / 'var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json'
    evidence_path = ROOT / 'docs/evidence/source-audit-to/progressive-core-20261105/soft-hyphen-delta-candidate.json'
    assert sha(delta_path) == '97db4be22c1a8d61c966df11a2dea4b0a19e3a3a9a22bf0dee7b804776e3b512'
    assert sha(evidence_path) == '0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732'
    expected = apply_source(original, json.loads(delta_path.read_bytes()), json.loads(evidence_path.read_bytes()))
    rows = []; relations = []
    for part in receipt['parts']:
        file = RECEIPT_ROOT / part['path']; assert sha(file) == part['sha256']
        decoded = gzip.decompress(file.read_bytes())
        assert hashlib.sha256(decoded).hexdigest() == part['decoded_sha256']
        assert len(decoded) == part['decoded_bytes']
        lines = decoded.splitlines(keepends=True); assert len(lines) == part['records']
        for line in lines:
            row = json.loads(line)
            if part['kind'] == 'items' and row['source_id'] == 'to-dct-ei': rows.append((line, row))
            elif part['kind'] == 'relations': relations.append(row)
    canonical = lambda o: json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    assert {r['id']: canonical(r) for _, r in rows} == {r['id']: canonical(r) for r in expected}
    assert len(rows) == 459 and len(relations) == 93
    source = next(s for s in receipt['sources'] if s['id'] == 'to-dct-ei')
    coverage = [r for r in receipt['coverage'] if 'to-dct-ei' in r.get('source_ids', [])]
    samples = [s for s in receipt['verification']['samples'] if s.get('source_id') == 'to-dct-ei']
    out = run / 'staged-to'; out.mkdir(exist_ok=False)
    (out / 'items.jsonl').write_bytes(b''.join(line for line, _ in rows))
    for name, value in [('source', source), ('coverage', coverage), ('samples', samples)]:
        (out / (name + '.json')).write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n')
    report = {'source_id': 'to-dct-ei', 'receipt': str(RECEIPT.relative_to(ROOT)), 'receipt_sha256': RECEIPT_SHA,
              'producer': 'previously guarded real source receipt, rechecked against reviewed pure delta and exact ECA preimages',
              'items': 459, 'changed_texts': sum(a['text'] != b['text'] for a, b in zip(original, expected)),
              'relations_in_receipt': 93, 'relation_action': 'Keep all exact ECA relations: IDs and nontext fields unchanged',
              'samples': len(samples), 'sourcewhole_or_uf_approval_claimed': False,
              'outputs': {f.name: sha(f) for f in out.iterdir()}}
    (out / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__': main()
