#!/usr/bin/env python3
"""Bind the existing PR EI census to the immutable ca-41 continuation candidate.

Read-only over source and bundle inputs. This produces a candidate-specific
binding report; it does not install census metadata or assert beta acceptance.
"""
from collections import Counter
from decimal import Decimal
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
SOURCE = "pr-referencial-eief-2025"
MANIFEST = ROOT / "data/bundles/ca-41c0553542d47d558786.manifest.json"
CENSUS = ROOT / "docs/evidence/source-audit-pr/pr-independent-denominator.json"
ADAPTER = ROOT / "data/manifests/uncoded/pr-items.json"
PDF = ROOT / "data/raw/PR/pr-referencial-eief-2025.pdf"
OUTPUT = Path(__file__).with_name("ca41-census-binding-20261105.json")
DRAFT_BINDING = Path(__file__).with_name("binding-v2.json")
PINS = {
    CENSUS: "ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7",
    ADAPTER: "55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00",
    PDF: "ce72aefb003c006d41e0912bc0744eaf2fb6dfca941d6de716293b593a495f46",
    DRAFT_BINDING: "82214c00d26f116315dbcf3210ea41e3d60999639027c2c574d71208a1fcc3dc",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in sorted(value.items())}
    if isinstance(value, list):
        return [canonical(item) for item in value]
    if isinstance(value, float):
        return Decimal(str(value))
    return value


def read_pinned(path):
    data = path.read_bytes()
    expected = PINS[path]
    if sha(data) != expected:
        raise ValueError(f"input checksum differs: {path.relative_to(ROOT)}")
    return data


def main():
    manifest_bytes = MANIFEST.read_bytes()
    manifest_sha = sha(manifest_bytes)
    manifest_pin = MANIFEST.with_name(MANIFEST.name + ".sha256").read_text().split()[0]
    if manifest_sha != manifest_pin:
        raise ValueError("ca-41 manifest checksum differs from its sidecar")
    manifest = json.loads(manifest_bytes)
    census = json.loads(read_pinned(CENSUS))
    adapter = json.loads(read_pinned(ADAPTER))
    read_pinned(PDF)
    if manifest.get("id") != "ca-41c0553542d47d558786":
        raise ValueError("unexpected candidate identity")
    if census.get("source_id") != SOURCE or census.get("artifact_sha256") != PINS[PDF]:
        raise ValueError("census source identity differs")

    expected_rows = [
        row for row in census["expected_entries"]
        if row.get("header", "").startswith("ORGANIZADOR CURRICULAR")
    ]
    expected_by_id = {row["id"]: row for row in expected_rows}
    if len(expected_by_id) != len(expected_rows) or len(expected_rows) != 1936:
        raise ValueError("unexpected or duplicate census IDs")
    adapter_by_id = {row["id"]: row for row in adapter if row.get("source_id") == SOURCE}
    if len(adapter_by_id) != sum(row.get("source_id") == SOURCE for row in adapter):
        raise ValueError("duplicate adapter IDs for source")

    candidate_by_id = {}
    shard_receipts = []
    item_parts = [part for part in manifest["parts"] if part.get("kind") == "items"]
    for part in item_parts:
        packed = (ROOT / part["path"]).read_bytes()
        if len(packed) != part["bytes"] or sha(packed) != part["sha256"]:
            raise ValueError(f"packed shard checksum differs: {part['path']}")
        decoded = gzip.decompress(packed)
        lines = decoded.splitlines()
        if (len(decoded) != part["decoded_bytes"] or sha(decoded) != part["decoded_sha256"]
                or len(lines) != part["records"]):
            raise ValueError(f"decoded shard integrity differs: {part['path']}")
        matched = 0
        for line in lines:
            row = json.loads(line, parse_float=Decimal)
            if row.get("source_id") == SOURCE:
                if row["id"] in candidate_by_id:
                    raise ValueError(f"duplicate candidate source ID: {row['id']}")
                candidate_by_id[row["id"]] = row
                matched += 1
        shard_receipts.append({"path": part["path"], "sha256": part["sha256"],
                               "records": part["records"], "source_records": matched})

    fields = ("id", "source_id", "code", "kind", "text", "positions", "evidence")
    missing_candidate = sorted(set(expected_by_id) - set(candidate_by_id))
    extra_candidate_ei = sorted(
        item_id for item_id, row in candidate_by_id.items()
        if any(position.get("stage") == "EI" for position in row.get("positions", []))
        and item_id not in expected_by_id
    )
    field_mismatches = []
    for item_id in sorted(set(expected_by_id) & set(candidate_by_id)):
        expected = adapter_by_id.get(item_id)
        actual = candidate_by_id[item_id]
        if expected is None:
            field_mismatches.append({"id": item_id, "fields": ["missing_adapter_record"]})
            continue
        differs = [field for field in fields
                   if canonical(expected.get(field)) != canonical(actual.get(field))]
        if differs:
            field_mismatches.append({"id": item_id, "fields": differs})

    scopes = Counter()
    for row in expected_rows:
        item = candidate_by_id.get(row["id"])
        if item and item.get("positions"):
            position = item["positions"][0]
            scopes[(position.get("component"), position.get("age_group"))] += 1
    candidate_samples = manifest.get("verification", {}).get("base_verification", {}).get("samples", [])
    pr_samples = [sample for sample in candidate_samples if sample.get("source_id") == SOURCE]
    draft_binding = json.loads(read_pinned(DRAFT_BINDING))
    draft_samples = draft_binding["drafts"]
    if len(draft_samples) != 30:
        raise ValueError("unexpected draft sample count")
    candidate_samples_by_id = {sample.get("item_id"): sample for sample in pr_samples}
    sample_identity_mismatches = []
    sample_matches = []
    for draft in draft_samples:
        current = candidate_samples_by_id.get(draft["item_id"])
        if current is None:
            continue
        expected_component = draft["stratum"]["component"]
        mismatched = []
        if current.get("source_id") != draft["source_id"]:
            mismatched.append("source_id")
        if current.get("code") != draft["code"]:
            mismatched.append("code")
        if current.get("page") != draft["page"]:
            mismatched.append("page")
        if current.get("stage") != "EI":
            mismatched.append("stage")
        if current.get("component") != expected_component:
            mismatched.append("component")
        if mismatched:
            sample_identity_mismatches.append({"item_id": draft["item_id"], "fields": mismatched})
        else:
            sample_matches.append(draft["item_id"])
    supplemental_ei = [
        row for item_id, row in candidate_by_id.items()
        if item_id not in expected_by_id
        and any(pos.get("stage") == "EI" for pos in row.get("positions", []))
    ]
    supplemental_component_counts = Counter(
        position.get("component")
        for row in supplemental_ei
        for position in row.get("positions", [])
        if position.get("stage") == "EI"
    )
    supplemental_position_origins = Counter(
        position.get("position_origin")
        for row in supplemental_ei
        for position in row.get("positions", [])
        if position.get("stage") == "EI"
    )

    result = {
        "source_id": SOURCE,
        "candidate_id": manifest["id"],
        "candidate_manifest_sha256": manifest_sha,
        "source_sha256": PINS[PDF],
        "census_sha256": PINS[CENSUS],
        "adapter_sha256": PINS[ADAPTER],
        "prior_sample_draft_binding_sha256": PINS[DRAFT_BINDING],
        "census_ei_count": len(expected_rows),
        "candidate_source_item_count": len(candidate_by_id),
        "candidate_source_ei_count": sum(
            any(pos.get("stage") == "EI" for pos in row.get("positions", []))
            for row in candidate_by_id.values()
        ),
        "matched_census_ids": len(set(expected_by_id) & set(candidate_by_id)),
        "missing_candidate_ids": missing_candidate,
        "supplemental_ei_records_outside_organizer_census": len(supplemental_ei),
        "supplemental_ei_component_counts": dict(sorted(supplemental_component_counts.items())),
        "supplemental_ei_position_origin_counts": dict(sorted(supplemental_position_origins.items())),
        "field_mismatches_against_adapter": field_mismatches,
        "scope_counts": [
            {"component": key[0], "printed_age_group": key[1], "count": count}
            for key, count in sorted(scopes.items())
        ],
        "candidate_sample_count_for_source": len(pr_samples),
        "review_draft_count": len(draft_samples),
        "review_draft_ids_present_in_candidate_samples": len(sample_matches) + len(sample_identity_mismatches),
        "review_draft_ids_matching_candidate_sample_identity": sample_matches,
        "review_draft_identity_mismatches": sample_identity_mismatches,
        "review_draft_ids_missing_from_candidate_samples": sorted(
            draft["item_id"] for draft in draft_samples
            if draft["item_id"] not in candidate_samples_by_id
        ),
        "item_shards_verified": shard_receipts,
        "method": "Verify every ca-41 item shard against manifest compressed and decoded hashes; compare source EI census IDs to candidate records and compare seven identity/content/position/evidence fields to the pinned adapter, with JSON numeric values normalized through Decimal.",
        "limitations": [
            "The existing independent census and adapter retain prior provenance; this report binds them to ca-41 but does not redo source completeness review.",
            "The 223 EI records outside the six organizer-header census strata are retained in the inventory; their age group is unresolved and their role in progressive-core coverage needs documentary reconciliation.",
            "No OCR, PDF extraction, visual review, pedagogy review, or relation graph reconciliation was performed.",
            "Matching evidence metadata to the adapter is not itself an independent position attestation.",
            "Existing ca-41 samples remain governed by their own actor and scope; no draft sample is promoted by this report.",
            "This is a read-only evidence report. No census metadata, bundle, publication, candidate pointer, or QA resource was changed.",
        ],
    }
    raw = (json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode()
    with OUTPUT.open("xb") as output:
        output.write(raw)
    print(json.dumps({"report": str(OUTPUT.relative_to(ROOT)), "sha256": sha(raw),
                      "matched": result["matched_census_ids"],
                      "mismatches": len(field_mismatches),
                      "missing": len(missing_candidate),
                      "supplemental_ei": len(supplemental_ei),
                      "candidate_samples": len(pr_samples),
                      "draft_samples": len(draft_samples),
                      "draft_ids_present": result["review_draft_ids_present_in_candidate_samples"],
                      "draft_identity_matches": len(sample_matches)}))


if __name__ == "__main__":
    main()
