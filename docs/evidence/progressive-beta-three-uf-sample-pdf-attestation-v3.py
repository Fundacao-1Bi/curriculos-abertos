#!/usr/bin/env python3
"""Correlate existing PA/CE/SE samples with literal text on pinned PDF pages.

This is a bounded page-level body-text check, not visual review, a census, or UF
acceptance. It reads only pages already named by the sample records.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = "data/bundles/common-base-20261105/snapshot.manifest.json"
BINDING = "var/jobs/progressive-beta-three-uf-sample-binding-20261106-r1/sample-binding-report.json"
GATE = "docs/evidence/common-base-20261105/progressive-release-check.json"
EXPECTED_MANIFEST_SHA256 = "03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55"


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    value = re.sub(r"-\s+", "", value)
    return re.sub(r"[^a-z0-9]+", "", value)


def main() -> dict:
    manifest_bytes = (ROOT / MANIFEST).read_bytes()
    assert sha_bytes(manifest_bytes) == EXPECTED_MANIFEST_SHA256, "base manifest pin changed"
    manifest = json.loads(manifest_bytes)
    binding = json.loads((ROOT / BINDING).read_text())
    gate_bytes = (ROOT / GATE).read_bytes()
    gate = json.loads(gate_bytes)
    sources = {source["id"]: source for source in manifest["sources"]}
    part_by_id = {sample["item_id"]: sample for uf in binding["ufs"].values()
                  for sample in uf["samples"]}
    all_items = {}
    import gzip
    for part in manifest["parts"]:
        if part.get("kind") != "items":
            continue
        compressed = (ROOT / part["path"]).read_bytes()
        assert len(compressed) == part["bytes"] and sha_bytes(compressed) == part["sha256"], part["path"]
        payload = gzip.decompress(compressed)
        assert len(payload) == part["decoded_bytes"] and sha_bytes(payload) == part["decoded_sha256"], part["path"]
        for line in payload.splitlines():
            item = json.loads(line)
            if item.get("id") in part_by_id:
                assert item["id"] not in all_items, f"duplicate sampled item {item['id']}"
                all_items[item["id"]] = item

    source_pages = collections.defaultdict(set)
    for sample in part_by_id.values():
        source_pages[sample["source_id"]].add(sample["page"])
    source_results = {}
    for source_id in sorted(source_pages):
        source = sources[source_id]
        pdf_path = ROOT / source["local_path"]
        pdf_bytes = pdf_path.read_bytes()
        pdf_hash = sha_bytes(pdf_bytes)
        assert pdf_hash == source["sha256"], f"PDF hash mismatch for {source_id}"
        reader = PdfReader(str(pdf_path), strict=False)
        rows = []
        for sample in part_by_id.values():
            if sample["source_id"] != source_id:
                continue
            item = all_items[sample["item_id"]]
            page_number = sample["page"]
            if page_number < 1 or page_number > len(reader.pages):
                rows.append({"item_id": sample["item_id"], "page": page_number, "status": "page_out_of_range"})
                continue
            page_text = reader.pages[page_number - 1].extract_text() or ""
            page_norm = normalize(page_text)
            evidence = next((entry for entry in item.get("evidence", [])
                             if entry.get("source_id") == source_id and entry.get("page") == page_number
                             and isinstance(entry.get("excerpt"), str) and entry["excerpt"].strip()), None)
            excerpt_norm = normalize(evidence["excerpt"]) if evidence else ""
            text_norm = normalize(item.get("normalized_text", ""))
            code_norm = normalize(sample.get("code") or "")
            excerpt_found = bool(excerpt_norm and excerpt_norm in page_norm)
            code_found = bool(not code_norm or code_norm in page_norm)
            text_found = bool(text_norm and text_norm in page_norm)
            status = "sample_body_literal_match" if text_found and code_found else "needs_visual_review"
            rows.append({
                "item_id": sample["item_id"], "stage": sample["stage"], "component": sample["component"],
                "page": page_number, "code": sample.get("code"), "excerpt_found": excerpt_found,
                "code_found_or_not_applicable": code_found, "full_normalized_item_text_found": text_found,
                "status": status,
            })
        source_results[source_id] = {
            "pdf_path": source["local_path"], "pdf_sha256": pdf_hash, "page_count": len(reader.pages),
            "sample_count": len(rows),
            "sample_body_literal_matches": sum(row.get("status") == "sample_body_literal_match" for row in rows),
            "needs_visual_review": sum(row.get("status") != "sample_body_literal_match" for row in rows),
            "full_normalized_item_text_matches": sum(row.get("full_normalized_item_text_found", False) for row in rows),
            "sample_pages": sorted(source_pages[source_id]), "samples": rows,
        }
    return {
        "schema": "progressive-beta-three-uf-sample-pdf-attestation/3",
        "method": "verify PDF hashes; extract text only from pages named by structurally bound samples; compare the full normalized item body and printed code; retain evidence excerpt match as a diagnostic",
        "base": {"id": manifest["id"], "manifest": MANIFEST, "sha256": sha_bytes(manifest_bytes)},
        "binding_report": {"path": BINDING, "sha256": sha_bytes((ROOT / BINDING).read_bytes())},
        "gate": {"path": GATE, "sha256": sha_bytes(gate_bytes), "ufs_progressive_ready": gate["ufs_progressive_ready"]},
        "sources": source_results,
        "limits": [
            "Native PDF text correlation does not replace page-image visual review or an independent source census.",
            "A successful page match is sample-level evidence only; it does not establish source completeness or UF readiness.",
            "OCR-only or malformed text pages remain flagged for visual review.",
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
    report = json.loads(data)
    print(json.dumps({"report": args.output, "sha256": sha_bytes(data), "sources": {
        key: {name: value[name] for name in ("sample_count", "sample_body_literal_matches", "needs_visual_review", "full_normalized_item_text_matches")}
        for key, value in report["sources"].items()
    }}))
