"""Build a detached progressive-em combined RS census + GO canonical receipt /3."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from progressive_em_canonical import build_combined_metadata_successor_receipt_v3


def main(argv=None):
    parser = argparse.ArgumentParser(description=(
        'Build a detached canonical successor /3 envelope for the exact combined '
        'RS MAT census + selector-bound GO p464 sample. This does not accept data '
        'or establish readiness; the progressive-em gate recomputes all pins.'))
    for name in ('parent-manifest', 'parent-manifest-sha256', 'successor-manifest',
                 'successor-manifest-sha256', 'composition-plan', 'composition-plan-sha256',
                 'selector-replay', 'selector-replay-sha256', 'preservation-report',
                 'preservation-report-sha256', 'item-id', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    for name in ('parent_manifest_sha256', 'successor_manifest_sha256',
                 'composition_plan_sha256', 'selector_replay_sha256',
                 'preservation_report_sha256'):
        if re.fullmatch(r'[a-f0-9]{64}', getattr(args, name)) is None:
            parser.error(f'--{name.replace("_", "-")} must be a lowercase SHA-256')
    try:
        output = (ROOT / args.output).resolve()
        if not output.is_relative_to(ROOT.resolve()) or output.exists():
            raise ValueError('Output must be a new path inside project root')
        receipt = build_combined_metadata_successor_receipt_v3(
            ROOT, args.parent_manifest, args.parent_manifest_sha256,
            args.successor_manifest, args.successor_manifest_sha256,
            args.composition_plan, args.composition_plan_sha256,
            args.selector_replay, args.selector_replay_sha256,
            args.preservation_report, args.preservation_report_sha256,
            [args.item_id])
        output.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(receipt, ensure_ascii=False, indent=2).encode('utf8') + b'\n'
        with output.open('xb') as stream:
            stream.write(raw)
        print(json.dumps({'receipt': str(output.relative_to(ROOT)),
                          'sha256': hashlib.sha256(raw).hexdigest(),
                          'schema': receipt['schema'], 'status': 'detached_not_approval'}))
        return 0
    except Exception as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
