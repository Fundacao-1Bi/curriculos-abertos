#!/usr/bin/env python3
"""Bind existing PA/CE/SE sample records to the pinned common-base shards.

This is a structural candidate-specific inventory only. It does not review PDF
text, create independent censuses, attest sample positions, or approve a UF.
"""
from __future__ import annotations

import argparse
import collections
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "data/bundles/common-base-20261105/snapshot.manifest.json"
GATE = "docs/evidence/common-base-20261105/progressive-release-check.json"
TARGETS = {"PA", "CE", "SE"}
EXPECTED_MANIFEST_SHA256 = "03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> dict:
    manifest_bytes = (ROOT / MANIFEST).read_bytes()
    gate_bytes = (ROOT / GATE).read_bytes()
    assert sha(manifest_bytes) == EXPECTED_MANIFEST_SHA256, "manifest pin changed"
    manifest = json.loads(manifest_bytes)
    gate = json.loads(gate_bytes)
    assert manifest.get("id") == "ca-ded979edfd000badc9ec"
    assert gate.get("bundle_sha256") == sha(manifest_bytes)

    sources = {source.get("id"): source for source in manifest.get("sources", [])}
    items: dict[str, list[dict]] = collections.defaultdict(list)
    parts = [part for part in manifest.get("parts", []) if part.get("kind") == "items"]
    compressed_bytes = decoded_bytes = 0
    for part in parts:
        compressed = (ROOT / part["path"]).read_bytes()
        assert len(compressed) == part["bytes"] and sha(compressed) == part["sha256"], part["path"]
        decoded = gzip.decompress(compressed)
        assert len(decoded) == part["decoded_bytes"] and sha(decoded) == part["decoded_sha256"], part["path"]
        lines = decoded.splitlines()
        assert len(lines) == part["records"], part["path"]
        compressed_bytes += len(compressed)
        decoded_bytes += len(decoded)
        for line in lines:
            item = json.loads(line)
            if item.get("uf") in TARGETS:
                items[item["id"]].append(item)

    samples = manifest.get("verification", {}).get("samples", [])
    result = {}
    for uf in sorted(TARGETS):
        selected = [sample for sample in samples if isinstance(sample, dict) and sample.get("uf") == uf]
        counts = collections.Counter()
        sample_rows = []
        for sample in selected:
            source_id = sample.get("source_id")
            matches = items.get(sample.get("item_id"), [])
            if len(matches) != 1:
                counts["item_missing_or_duplicate"] += 1
                continue
            item = matches[0]
            if item.get("source_id") != source_id:
                counts["source_mismatch"] += 1
            source = sources.get(source_id)
            if source is None or sample.get("artifact_sha256") != source.get("sha256"):
                counts["source_hash_mismatch"] += 1
            if sample.get("code") != item.get("code"):
                counts["code_mismatch"] += 1
            positions = {(position.get("stage"), position.get("component") or position.get("area"))
                         for position in item.get("positions", []) if isinstance(position, dict)}
            if (sample.get("stage"), sample.get("component")) not in positions:
                counts["position_mismatch"] += 1
            pages = {evidence.get("page") for evidence in item.get("evidence", [])
                     if isinstance(evidence, dict) and evidence.get("source_id") == source_id
                     and isinstance(evidence.get("excerpt"), str) and evidence["excerpt"].strip()}
            if sample.get("page") not in pages:
                counts["page_anchor_mismatch"] += 1
            if (sample.get("method") != "stratified-hash-first-last-v1"
                    or sample.get("actor_type") != "automated"
                    or sample.get("actor_id") != "curriculos-abertos:deterministic-page-check"):
                counts["method_mismatch"] += 1
            sample_rows.append({key: sample.get(key) for key in
                                ("item_id", "source_id", "stage", "component", "page", "code", "artifact_sha256")})
        uf_scopes = [scope for scope in gate.get("scope_readiness", []) if scope.get("uf") == uf]
        result[uf] = {
            "sample_count": len(selected),
            "sample_source_counts": dict(sorted(collections.Counter(s.get("source_id") for s in selected).items())),
            "structural_mismatches": dict(sorted(counts.items())),
            "gate_scopes": len(uf_scopes),
            "gate_progressive_ready_scopes": sum(scope.get("progressive_ready") is True for scope in uf_scopes),
            "gate_missing_sample_sources": dict(sorted(collections.Counter(
                source_id for scope in uf_scopes for source_id in scope.get("missing_sample_source_ids", [])).items())),
            "samples": sample_rows,
        }
    return {
        "schema": "progressive-beta-three-uf-sample-binding/1",
        "method": "verify every item shard hash and structurally match each existing PA/CE/SE sample to one current item",
        "candidate": {"id": manifest["id"], "manifest": MANIFEST, "sha256": sha(manifest_bytes)},
        "gate": {"path": GATE, "sha256": sha(gate_bytes), "profile": gate.get("profile"),
                 "ufs_progressive_ready": gate.get("ufs_progressive_ready"),
                 "progressive_ready_scopes": gate.get("progressive_ready_scopes"),
                 "required_scopes": gate.get("required_scopes")},
        "verified_item_parts": {"count": len(parts), "compressed_bytes": compressed_bytes, "decoded_bytes": decoded_bytes},
        "ufs": result,
        "limits": [
            "Structural matching does not independently verify literal sample text against source PDFs.",
            "No progressive census or position attestation is added by this report.",
            "This report is not a release check, source receipt, or UF acceptance.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, help="new report path relative to repository root")
    args = parser.parse_args()
    output = ROOT / args.output
    data = (json.dumps(main(), ensure_ascii=False, indent=2) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(data)
    print(json.dumps({"report": args.output, "sha256": sha(data),
                      "sample_counts": {uf: value["sample_count"] for uf, value in json.loads(data)["ufs"].items()},
                      "structural_mismatches": {uf: value["structural_mismatches"] for uf, value in json.loads(data)["ufs"].items()}}))
