#!/usr/bin/env python3
"""Recheck existing EI position attestations against common-base preimages."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "pipeline"))
from progressive_literal_attestation import verify_literal_attestation  # noqa: E402

REVIEW_DIR = ROOT / "docs/evidence/sp-ei-primary-review-20261105"
DRAFT = REVIEW_DIR / "position-delta-draft-v4.json"
SAMPLE_REPORT = REVIEW_DIR / "current-sample-verification.json"
PORTABILITY_REPORT = REVIEW_DIR / "portability-common-base-20261105.json"
SOURCE = {
    "id": "sp-curriculo-eief-isbn",
    "sha256": "f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500",
    "local_path": "data/raw/SP/sp-curriculo-eief-isbn.pdf",
    "uf": "SP",
}
REPORT = REVIEW_DIR / "position-attestations-common-base-20261105.json"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=REPORT)
    args = parser.parse_args()

    draft_bytes = DRAFT.read_bytes()
    draft = json.loads(draft_bytes)
    sample_report_bytes = SAMPLE_REPORT.read_bytes()
    sample_report = json.loads(sample_report_bytes)
    portability_bytes = PORTABILITY_REPORT.read_bytes()
    portability = json.loads(portability_bytes)
    if not portability.get("preimage_portability_passed"):
        raise SystemExit("common-base item preimage portability has not passed")
    if draft.get("manifest_sha256") != portability.get("manifest_sha256"):
        raise SystemExit("position draft and portability report pin different manifests")
    if sample_report.get("manifest_sha256") != portability.get("manifest_sha256"):
        raise SystemExit("sample report and portability report pin different manifests")

    current_samples = {row["item_id"]: row for row in sample_report["items"]}
    comparisons = []
    for proposal in draft["items"]:
        item = json.loads(json.dumps(proposal["preimage"]["item"]))
        item["positions"] = proposal["proposed_positions"]
        sample_row = current_samples.get(item["id"])
        if sample_row is None:
            raise SystemExit(f"sample binding missing for {item['id']}")
        attestation = REVIEW_DIR / "position-attestations-v1" / f"{item['code']}.json"
        if not attestation.is_file():
            raise SystemExit(f"position attestation missing: {attestation}")
        attestation_bytes = attestation.read_bytes()
        sample = {
            "item_id": item["id"],
            "code": item.get("code"),
            "page": sample_row["page"],
            "source_id": item["source_id"],
            "uf": item["uf"],
            "stage": "EI",
            "component": proposal["proposed_positions"][0].get("component"),
            "text_sha256": sha(item["text"].encode("utf-8")),
            "artifact_sha256": SOURCE["sha256"],
            "position_attestation": {
                "path": str(attestation.relative_to(ROOT)),
                "sha256": sha(attestation_bytes),
            },
        }
        passed = verify_literal_attestation(ROOT, item, SOURCE, sample,
                                            position_only=True)
        scope_pin = json.loads(attestation_bytes)["scope_review"]
        comparisons.append({
            "item_id": item["id"],
            "code": item["code"],
            "text_sha256": sample["text_sha256"],
            "positions_sha256": proposal["positions_preimage_sha256"],
            "position_attestation": sample["position_attestation"],
            "scope_review": scope_pin,
            "verifier_passed": passed,
        })

    if len(comparisons) != len(draft["items"]) or not all(
            row["verifier_passed"] for row in comparisons):
        raise SystemExit("one or more EI position attestations failed against proposed postimages")

    result = {
        "schema": "sp-position-attestation-portability/1",
        "candidate": portability["candidate"],
        "manifest_sha256": portability["manifest_sha256"],
        "source_id": SOURCE["id"],
        "source_sha256": SOURCE["sha256"],
        "position_draft": {
            "path": str(DRAFT.relative_to(ROOT)),
            "sha256": sha(draft_bytes),
        },
        "sample_report": {
            "path": str(SAMPLE_REPORT.relative_to(ROOT)),
            "sha256": sha(sample_report_bytes),
        },
        "item_preimage_portability_report": {
            "path": str(PORTABILITY_REPORT.relative_to(ROOT)),
            "sha256": sha(portability_bytes),
        },
        "verified_count": len(comparisons),
        "failed_count": 0,
        "items": comparisons,
        "limits": [
            "Position proofs were checked against the exact proposed postimages; no position delta was applied.",
            "This does not validate a progressive census, sample-stratum coverage, or SP progressive acceptance.",
            "Six EI text corrections remain a separate uninstalled typographic proposal.",
        ],
    }
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({
        "candidate": result["candidate"],
        "manifest_sha256": result["manifest_sha256"],
        "verified_count": result["verified_count"],
        "failed_count": result["failed_count"],
        "report": str(args.output.relative_to(ROOT)),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
