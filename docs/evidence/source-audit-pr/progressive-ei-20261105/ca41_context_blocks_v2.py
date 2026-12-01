#!/usr/bin/env python3
"""Create an immutable ca41-bound inventory of 223 EI records outside census."""
from collections import Counter, defaultdict
from decimal import Decimal
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
SOURCE = "pr-referencial-eief-2025"
MANIFEST = ROOT / "data/bundles/ca-41c0553542d47d558786.manifest.json"
CENSUS = ROOT / "docs/evidence/source-audit-pr/pr-independent-denominator.json"
ADAPTER = ROOT / "data/manifests/uncoded/pr-items.json"
PDF = ROOT / "data/raw/PR/pr-referencial-eief-2025.pdf"
OUTPUT = HERE / "ca41-context-blocks-v2-20261105.json"
PINNED = {
    CENSUS: "ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7",
    ADAPTER: "55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00",
    PDF: "ce72aefb003c006d41e0912bc0744eaf2fb6dfca941d6de716293b593a495f46",
}
CONTEXT_COMPONENTS = [
    "O eu, o outro e o nós",
    "Corpo, gestos e movimentos",
    "Traços, sons, cores e formas",
    "Escuta, fala, pensamento e imaginação",
    "Espaços, tempos, quantidades, relações e transformações",
]
FIELDS = ("id", "source_id", "code", "kind", "text", "positions", "evidence")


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


def json_safe(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [json_safe(item) for item in value]
    return value


def header_component_bindings(headers):
    values = [str(value) for value in (headers or {}).values()]
    found = [component for component in CONTEXT_COMPONENTS
             if any(component.casefold() in value.casefold() for value in values)]
    return found


def record_binding(row, classification):
    evidence = row.get("evidence", [])
    ev = evidence[0] if evidence else {}
    positions = [p for p in row.get("positions", []) if p.get("stage") == "EI"]
    position = positions[0] if positions else {}
    context = row.get("source_context", {})
    headers = context.get("column_headers", {})
    found = header_component_bindings(headers)
    component = position.get("component")
    unique_header = (len(found) == 1 and found[0] == component)
    source_text = row.get("text", "")
    text_hash = sha(source_text.encode("utf-8"))
    return {
        "record_id": row["id"],
        "classification": classification,
        "source_id": row.get("source_id"),
        "code": row.get("code"),
        "kind": row.get("kind"),
        "text_sha256": text_hash,
        "stage": position.get("stage"),
        "component": component,
        "age_group": position.get("age_group"),
        "position_origin": position.get("position_origin"),
        "position_note": position.get("position_note"),
        "localized_source": {
            "page": ev.get("page"),
            "printed_page": ev.get("printed_page"),
            "section_or_row": ev.get("section"),
            "locator": ev.get("locator"),
            "method": ev.get("method"),
            "bbox": ev.get("bbox"),
            "table_index": context.get("source_table_index"),
            "row_index": context.get("table_row"),
            "column_index": context.get("source_column_index"),
        },
        "localized_header_binding": {
            "matching_components_in_source_headers": found,
            "component_match_unique": unique_header,
            "basis": "unique exact component-name occurrence in pinned candidate source_context.column_headers, agreeing with EI position.component",
        },
        "census_parent_binding": {
            "parent_census_id": None,
            "status": "not_deterministic_from_existing_fields",
            "reason": "This record is an aggregated source table block, while census entries are independent raw-word bullets; a block can contain multiple matching census texts and has no one-to-one parent field.",
        },
    }


def main():
    manifest_bytes = MANIFEST.read_bytes()
    manifest_sha = sha(manifest_bytes)
    manifest_pin = MANIFEST.with_name(MANIFEST.name + ".sha256").read_text().split()[0]
    if manifest_sha != manifest_pin:
        raise ValueError("ca41 manifest checksum differs from sidecar")
    manifest = json.loads(manifest_bytes)
    if manifest.get("id") != "ca-41c0553542d47d558786":
        raise ValueError("unexpected candidate identity")
    for path, expected in PINNED.items():
        if sha(path.read_bytes()) != expected:
            raise ValueError(f"pinned input checksum differs: {path.relative_to(ROOT)}")
    census = json.loads(CENSUS.read_text())
    adapter = json.loads(ADAPTER.read_text())
    if census.get("source_id") != SOURCE or census.get("artifact_sha256") != PINNED[PDF]:
        raise ValueError("census/source identity differs")

    census_rows = [r for r in census["expected_entries"]
                   if r.get("header", "").startswith("ORGANIZADOR CURRICULAR")]
    census_ids = {r["id"] for r in census_rows}
    if len(census_ids) != len(census_rows) or len(census_rows) != 1936:
        raise ValueError("unexpected census row identity/count")
    adapter_by_id = {r["id"]: r for r in adapter if r.get("source_id") == SOURCE}
    if len(adapter_by_id) != sum(r.get("source_id") == SOURCE for r in adapter):
        raise ValueError("duplicate adapter source IDs")

    found = {}
    shard_receipts = []
    for part in manifest["parts"]:
        if part.get("kind") != "items":
            continue
        packed = (ROOT / part["path"]).read_bytes()
        if len(packed) != part["bytes"] or sha(packed) != part["sha256"]:
            raise ValueError(f"compressed shard checksum differs: {part['path']}")
        decoded = gzip.decompress(packed)
        lines = decoded.splitlines()
        if len(decoded) != part["decoded_bytes"] or sha(decoded) != part["decoded_sha256"] or len(lines) != part["records"]:
            raise ValueError(f"decoded shard integrity differs: {part['path']}")
        source_count = 0
        for line in lines:
            item = json.loads(line, parse_float=Decimal)
            if item.get("source_id") != SOURCE:
                continue
            source_count += 1
            if item["id"] in found:
                raise ValueError(f"duplicate candidate source item: {item['id']}")
            found[item["id"]] = item
        shard_receipts.append({"path": part["path"], "sha256": part["sha256"],
                               "decoded_sha256": part["decoded_sha256"],
                               "records": part["records"], "source_records": source_count})

    supplemental = [r for key, r in found.items()
                    if key not in census_ids and any(p.get("stage") == "EI" for p in r.get("positions", []))]
    context_rows = []
    computacao_rows = []
    other_rows = []
    for item in supplemental:
        ei = [p for p in item.get("positions", []) if p.get("stage") == "EI"]
        components = {p.get("component") for p in ei}
        if len(components) != 1:
            other_rows.append({"record_id": item["id"], "reason": "not exactly one EI component", "components": sorted(str(x) for x in components)})
            continue
        component = next(iter(components))
        if component == "Computação":
            computacao_rows.append(record_binding(item, "distinct_source_section_requires_review"))
        elif component in CONTEXT_COMPONENTS:
            context_rows.append(record_binding(item, "localized_context_block"))
        else:
            other_rows.append({"record_id": item["id"], "reason": "EI component outside expected review split", "component": component})
    context_rows.sort(key=lambda x: x["record_id"])
    computacao_rows.sort(key=lambda x: x["record_id"])

    adapter_mismatches = []
    adapter_missing = []
    for row in context_rows + computacao_rows:
        item_id = row["record_id"]
        expected = adapter_by_id.get(item_id)
        actual = found[item_id]
        if expected is None:
            adapter_missing.append(item_id)
            continue
        mismatch = [field for field in FIELDS if canonical(expected.get(field)) != canonical(actual.get(field))]
        if mismatch:
            adapter_mismatches.append({"record_id": item_id, "fields": mismatch})

    context_by_component = Counter(r["component"] for r in context_rows)
    context_headers_unique = sum(r["localized_header_binding"]["component_match_unique"] for r in context_rows)
    computacao_sections = Counter(r["localized_source"]["section_or_row"] for r in computacao_rows)
    fields_bound = [
        "candidate record id, source_id, code, kind and text hash",
        "EI stage and component, position age_group and position_origin",
        "source PDF page, printed page when present, section/row, locator, extraction method and bounding box",
        "source table/row/column indices when present",
        "localized header component, only when exactly one source header names the same component",
        "adapter equality checked for id, source_id, code, kind, text, positions and evidence",
    ]
    result = {
        "report_version": 2,
        "source_id": SOURCE,
        "candidate_id": manifest["id"],
        "pins": {
            "candidate_manifest_path": str(MANIFEST.relative_to(ROOT)),
            "candidate_manifest_sha256": manifest_sha,
            "candidate_manifest_sidecar_sha256": manifest_pin,
            "source_pdf_path": str(PDF.relative_to(ROOT)),
            "source_pdf_sha256": PINNED[PDF],
            "census_path": str(CENSUS.relative_to(ROOT)),
            "census_sha256": PINNED[CENSUS],
            "adapter_path": str(ADAPTER.relative_to(ROOT)),
            "adapter_sha256": PINNED[ADAPTER],
        },
        "census_rows": len(census_rows),
        "candidate_source_records": len([r for r in found.values()]),
        "supplemental_ei_records": len(supplemental),
        "classification_counts": {
            "localized_context_blocks": len(context_rows),
            "computacao_distinct_source_section_requires_review": len(computacao_rows),
            "unclassified_or_split_ambiguous": len(other_rows),
        },
        "localized_context_blocks": {
            "component_counts": dict(sorted(context_by_component.items())),
            "unique_header_component_bindings": context_headers_unique,
            "rows": context_rows,
        },
        "computacao_distinct_source_section": {
            "row_count": len(computacao_rows),
            "section_counts": dict(sorted(computacao_sections.items())),
            "review_status": "requires documentary and curricular review as a distinct source section",
            "rows": computacao_rows,
        },
        "unclassified_or_split_ambiguous": other_rows,
        "adapter_comparison": {
            "fields_compared": list(FIELDS),
            "missing_adapter_ids": adapter_missing,
            "mismatches": adapter_mismatches,
        },
        "item_shards_verified": shard_receipts,
        "fields_bound": fields_bound,
        "limits": [
            "This report inventories candidate-bound records and source locations; it does not edit or derive a candidate.",
            "The 201 context records attach to one field/component when the pinned source table header uniquely names that component and agrees with positions.component.",
            "Their local position.age_group is null and position_origin is code_context_local_grade_unverified; no local age group is inferred from code convention.",
            "A localized block may contain multiple objective bullets represented as separate census rows. Existing schema has no deterministic one-to-one parent pointer, so parent_census_id remains null for all rows.",
            "The 22 Computação records are retained as a separate source section; they are not folded into the five-field context groups and require review.",
            "Hash and adapter equality checks establish artifact identity and field agreement only; they do not independently prove PDF completeness, visual alignment, pedagogical adequacy, source applicability, progressive acceptance, publication status, or national acceptance.",
            "No PDF extraction, OCR, visual review, candidate mutation, test, QA, database, Docker, build, or release check was performed.",
        ],
        "method": "Verify the ca41 manifest sidecar and every item shard's compressed/decoded hashes; pin the source PDF, census and adapter; inventory EI records outside the 1,936 organizer-census IDs; bind context blocks only when their pinned source column headers uniquely identify the same EI component; keep Computação in its own source-section class; compare seven adapter/candidate identity-content-position-evidence fields.",
    }
    if len(context_rows) != 201 or len(computacao_rows) != 22 or other_rows:
        raise ValueError(f"unexpected classification counts: context={len(context_rows)}, computacao={len(computacao_rows)}, other={len(other_rows)}")
    if context_headers_unique != len(context_rows):
        raise ValueError("not all context blocks have unique matching source-header component bindings")
    if OUTPUT.exists():
        raise FileExistsError(f"refusing to overwrite immutable report: {OUTPUT}")
    raw = (json.dumps(json_safe(result), ensure_ascii=False, indent=2) + "\n").encode()
    with OUTPUT.open("xb") as f:
        f.write(raw)
    print(json.dumps({"report": str(OUTPUT.relative_to(ROOT)), "sha256": sha(raw),
                      "context": len(context_rows), "computacao": len(computacao_rows),
                      "unique_header_bindings": context_headers_unique,
                      "adapter_mismatches": len(adapter_mismatches), "adapter_missing": len(adapter_missing)}))


if __name__ == "__main__":
    main()
