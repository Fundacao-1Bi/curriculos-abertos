#!/usr/bin/env python3
"""Verify the 15 EI position-draft preimages against the pinned common base.

This is a read-only artifact check. It does not apply positions, mutate a
bundle, emit an inventory overlay, or run the progressive release gate.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "data/bundles/common-base-20261105/snapshot.manifest.json"
POINTER = ROOT / "data/bundles/continuation.json"
PROPOSAL = ROOT / "docs/evidence/sp-ei-primary-review-20261105/position-delta-draft-v4.json"
SOURCE_PDF = ROOT / "data/raw/SP/sp-curriculo-eief-isbn.pdf"
REPORT = ROOT / "docs/evidence/sp-ei-primary-review-20261105/portability-common-base-20261105.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":")).encode("utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=REPORT)
    args = parser.parse_args()

    pointer = json.loads(POINTER.read_text(encoding="utf-8"))
    manifest_bytes = MANIFEST.read_bytes()
    manifest = json.loads(manifest_bytes)
    proposal_bytes = PROPOSAL.read_bytes()
    proposal = json.loads(proposal_bytes)
    manifest_sha = sha(manifest_bytes)
    if manifest_sha != pointer["sha256"] or manifest["id"] != pointer["id"]:
        raise SystemExit("common-base manifest differs from continuation pointer")
    if proposal["manifest_sha256"] != manifest_sha:
        raise SystemExit("position draft is not pinned to the common-base manifest")
    source_sha = sha(SOURCE_PDF.read_bytes())
    if source_sha != proposal["source_sha256"]:
        raise SystemExit("EI/EF primary PDF differs from the position draft pin")

    targets = {row["item_id"]: row for row in proposal["items"]}
    if len(targets) != len(proposal["items"]):
        raise SystemExit("duplicate item IDs in position draft")
    found: dict[str, dict] = {}
    verified_shards = 0
    verified_records = 0
    for part in manifest["parts"]:
        if part["kind"] != "items":
            continue
        path = ROOT / part["path"]
        packed = path.read_bytes()
        if len(packed) != part["bytes"] or sha(packed) != part["sha256"]:
            raise SystemExit(f"compressed shard identity mismatch: {part['path']}")
        decoded = gzip.decompress(packed)
        if (len(decoded) != part["decoded_bytes"]
                or sha(decoded) != part["decoded_sha256"]):
            raise SystemExit(f"decoded shard identity mismatch: {part['path']}")
        lines = decoded.splitlines()
        if len(lines) != part["records"]:
            raise SystemExit(f"shard record count mismatch: {part['path']}")
        verified_shards += 1
        for line in lines:
            row = json.loads(line)
            verified_records += 1
            item_id = row.get("id")
            if item_id not in targets:
                continue
            if item_id in found:
                raise SystemExit(f"duplicate item ID in common base: {item_id}")
            found[item_id] = {
                "row": row,
                "raw_jsonl_sha256": sha(line),
                "canonical_item_sha256": sha(canonical(row)),
                "positions_sha256": sha(canonical(row.get("positions", []))),
                "shard": part["path"],
            }

    missing = sorted(set(targets) - set(found))
    if missing:
        raise SystemExit("draft item IDs missing from common base: " + ", ".join(missing))

    comparisons = []
    for item_id, draft in sorted(targets.items()):
        current = found[item_id]
        preimage = draft["preimage"]
        comparisons.append({
            "item_id": item_id,
            "code": draft["code"],
            "shard": current["shard"],
            "raw_jsonl_sha256": {
                "expected": preimage["raw_jsonl_sha256"],
                "actual": current["raw_jsonl_sha256"],
                "match": preimage["raw_jsonl_sha256"] == current["raw_jsonl_sha256"],
            },
            "canonical_item_sha256": {
                "expected": preimage["canonical_item_sha256"],
                "actual": current["canonical_item_sha256"],
                "match": preimage["canonical_item_sha256"] == current["canonical_item_sha256"],
            },
            "positions_sha256": {
                "expected": draft["positions_preimage_sha256"],
                "actual": current["positions_sha256"],
                "match": draft["positions_preimage_sha256"] == current["positions_sha256"],
            },
        })

    matches = all(
        field["match"]
        for row in comparisons
        for field in (row["raw_jsonl_sha256"], row["canonical_item_sha256"],
                      row["positions_sha256"])
    )
    result = {
        "schema": "sp-position-preimage-portability/1",
        "candidate": manifest["id"],
        "manifest_path": str(MANIFEST.relative_to(ROOT)),
        "manifest_sha256": manifest_sha,
        "continuation_pointer_sha256": sha(POINTER.read_bytes()),
        "proposal_path": str(PROPOSAL.relative_to(ROOT)),
        "proposal_file_sha256": sha(proposal_bytes),
        "proposal_status": proposal["status"],
        "source_id": "sp-curriculo-eief-isbn",
        "source_path": str(SOURCE_PDF.relative_to(ROOT)),
        "source_sha256": source_sha,
        "verified_item_shards": verified_shards,
        "verified_item_records": verified_records,
        "proposal_item_count": len(targets),
        "found_item_count": len(found),
        "preimage_portability_passed": matches,
        "comparisons": comparisons,
        "limits": [
            "Confirms exact item and positions preimages only; it does not approve the proposed positions.",
            "Does not establish source census completeness, sample stratification, or progressive acceptance.",
            "Does not apply a delta, change the bundle, emit an overlay, or run the release gate.",
        ],
    }
    if not matches:
        raise SystemExit(json.dumps(result, ensure_ascii=False, indent=2))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({k: result[k] for k in (
        "candidate", "manifest_sha256", "verified_item_shards",
        "verified_item_records", "proposal_item_count", "found_item_count",
        "preimage_portability_passed", "proposal_status")}, ensure_ascii=False, indent=2))
    print(f"report={args.output.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
