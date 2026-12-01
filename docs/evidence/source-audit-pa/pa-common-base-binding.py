#!/usr/bin/env python3
"""Bind PA's reviewed EI/EF sidecar to the immutable common-base shards.

This read-only audit compares selected fields; it does not certify SourceWhole,
source completeness, census, samples, pedagogy, or progressive UF readiness.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = "data/bundles/common-base-20261105/snapshot.manifest.json"
SIDECAR = "data/manifests/uncoded/pa-dcepa-habilidades-v1-combined-items.json"
SOURCE = "pa-dcepa-ei-ef"
EXPECTED_MANIFEST_SHA256 = "03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55"
EXPECTED_SIDECAR_SHA256 = "7294cebd0c8cd3008c7f9498312cd66268843aeabcbd94c4a158651cd7de9ed6"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> dict:
    manifest_bytes = (ROOT / MANIFEST).read_bytes()
    sidecar_bytes = (ROOT / SIDECAR).read_bytes()
    assert sha(manifest_bytes) == EXPECTED_MANIFEST_SHA256, "manifest pin changed"
    assert sha(sidecar_bytes) == EXPECTED_SIDECAR_SHA256, "sidecar pin changed"
    manifest = json.loads(manifest_bytes)
    sidecar = json.loads(sidecar_bytes)
    assert manifest.get("id") == "ca-ded979edfd000badc9ec"
    assert sidecar.get("source_id") == SOURCE

    sources = [source for source in manifest["sources"] if source.get("id") == SOURCE]
    assert len(sources) == 1
    source = sources[0]
    assert source.get("sha256") == sidecar.get("artifact_sha256")

    by_id: dict[str, dict] = {}
    item_parts = [part for part in manifest["parts"] if part.get("kind") == "items"]
    compressed_bytes = 0
    decoded_bytes = 0
    for part in item_parts:
        compressed = (ROOT / part["path"]).read_bytes()
        assert len(compressed) == part["bytes"] and sha(compressed) == part["sha256"], part["path"]
        decoded = gzip.decompress(compressed)
        assert len(decoded) == part["decoded_bytes"] and sha(decoded) == part["decoded_sha256"], part["path"]
        lines = decoded.splitlines()
        assert len(lines) == part["records"], part["path"]
        compressed_bytes += len(compressed)
        decoded_bytes += len(decoded)
        for line in lines:
            record = json.loads(line)
            if record.get("source_id") == SOURCE:
                assert record["id"] not in by_id, f"duplicate current ID: {record['id']}"
                by_id[record["id"]] = record

    mismatches: collections.Counter[str] = collections.Counter()
    sidecar_ids: set[str] = set()
    matched = 0
    for item in sidecar["items"]:
        ident = f"ca:{SOURCE}:section:{item['key']}"
        assert ident not in sidecar_ids, f"duplicate sidecar ID: {ident}"
        sidecar_ids.add(ident)
        record = by_id.get(ident)
        if record is None:
            mismatches["missing_id"] += 1
            continue
        matches = True
        for field in ("text", "kind", "code", "positions", "source_context"):
            if item.get(field) != record.get(field):
                mismatches[field] += 1
                matches = False
        parent = f"ca:{SOURCE}:section:{item['parent_key']}" if item.get("parent_key") else item.get("parent_id")
        if parent != record.get("parent_id"):
            mismatches["parent_id"] += 1
            matches = False
        evidence = json.loads(json.dumps(item.get("evidence")))
        if not isinstance(evidence, list) or not evidence:
            mismatches["evidence"] += 1
            matches = False
        else:
            evidence[0]["locator"] = item["locator"]
            if evidence != record.get("evidence"):
                mismatches["evidence"] += 1
                matches = False
        primary_page = next((entry.get("page") for entry in (record.get("evidence") or [])
                             if entry.get("source_id") == SOURCE), None)
        if item.get("page") != primary_page:
            mismatches["page"] += 1
            matches = False
        if matches:
            matched += 1

    extra = [record for ident, record in by_id.items() if ident not in sidecar_ids]
    return {
        "schema": "pa-common-base-selected-field-binding/1",
        "method": "verify all item shard hashes, then exact-compare selected sidecar fields to current source records",
        "candidate": {"id": manifest["id"], "manifest": MANIFEST, "sha256": sha(manifest_bytes)},
        "source": {"id": SOURCE, "artifact_sha256": source["sha256"], "current_record_count": len(by_id)},
        "sidecar": {"path": SIDECAR, "sha256": sha(sidecar_bytes), "record_count": len(sidecar["items"]),
                    "unique_ids": len(sidecar_ids), "matched_selected_fields": matched,
                    "mismatches": dict(sorted(mismatches.items()))},
        "fields_compared": ["text", "kind", "code", "positions", "source_context", "parent_id", "evidence", "primary_page"],
        "current_records_outside_sidecar": {
            "count": len(extra),
            "kind_counts": dict(sorted(collections.Counter(record.get("kind") for record in extra).items())),
        },
        "verified_item_parts": {"count": len(item_parts), "compressed_bytes": compressed_bytes, "decoded_bytes": decoded_bytes},
        "limits": [
            "Selected field binding does not prove full record equality or relation preservation.",
            "Sidecar comparison does not establish source completeness, SourceWhole, or equivalence of the separate MEC edition.",
            "No progressive census, anchored sample, documentary dependency review, or UF readiness is certified.",
            "The 361 current source records outside this sidecar are counted by kind but not source-audited here.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, help="new report path relative to repository root")
    args = parser.parse_args()
    output = ROOT / args.output
    report = main()
    data = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({"report": args.output, "sha256": sha(data), "matched": report["sidecar"]["matched_selected_fields"],
                      "candidate_records": report["source"]["current_record_count"],
                      "outside_sidecar": report["current_records_outside_sidecar"]["count"]}))
