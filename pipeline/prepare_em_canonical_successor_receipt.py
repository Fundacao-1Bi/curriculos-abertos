"""Create a detached portability envelope; release_check revalidates it against loaded shards."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from progressive_em_canonical import build_metadata_successor_receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=(
        'Build a detached progressive-em canonical metadata-successor receipt. '
        'This is not an approval or authenticator; the gate recomputes all bindings. '
        'Earlier sample-only plans are not reusable: prepare a new pinned payload/plan '
        'with explicit created_at and compose a new successor first.'))
    parser.add_argument('--parent-manifest', required=True)
    parser.add_argument('--parent-manifest-sha256', required=True)
    parser.add_argument('--successor-manifest', required=True)
    parser.add_argument('--successor-manifest-sha256', required=True)
    parser.add_argument('--composition-plan', required=True)
    parser.add_argument('--composition-plan-sha256', required=True)
    parser.add_argument('--selector-replay', required=True)
    parser.add_argument('--selector-replay-sha256', required=True)
    parser.add_argument('--item-id', action='append', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    for name in ('parent_manifest_sha256', 'successor_manifest_sha256',
                 'composition_plan_sha256', 'selector_replay_sha256'):
        if re.fullmatch(r'[a-f0-9]{64}', getattr(args, name)) is None:
            parser.error(f'--{name.replace("_", "-")} must be a lowercase SHA-256')
    try:
        output = (ROOT / args.output).resolve()
        if not output.is_relative_to(ROOT) or output.exists():
            raise ValueError('Output must be a new path inside the project root')
        receipt = build_metadata_successor_receipt(
            ROOT, args.parent_manifest, args.parent_manifest_sha256,
            args.successor_manifest, args.successor_manifest_sha256,
            args.composition_plan, args.composition_plan_sha256,
            args.selector_replay, args.selector_replay_sha256, args.item_id)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('x', encoding='utf-8') as stream:
            json.dump(receipt, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        print(json.dumps({'receipt': str(output.relative_to(ROOT)), 'status': 'detached_not_approval'}))
        return 0
    except Exception as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
