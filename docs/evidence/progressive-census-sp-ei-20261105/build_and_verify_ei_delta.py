#!/usr/bin/env python3
"""Prepare an inert, source-led EI census/sample delta and inspect it in memory."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
BASE_PATH = ROOT / "data/bundles/common-base-20261105/snapshot.manifest.json"
POINTER_PATH = ROOT / "data/bundles/continuation.json"
SOURCE_ID = "sp-curriculo-eief-isbn"
SOURCE_SHA = "f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500"
BASE_ID = "ca-ded979edfd000badc9ec"
BASE_SHA = "03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55"
PDF_PATH = ROOT / "data/raw/SP/sp-curriculo-eief-isbn.pdf"
POSITION_DRAFT = ROOT / "docs/evidence/sp-ei-primary-review-20261105/position-delta-draft-v4.json"
POSITION_PORTABILITY = ROOT / "docs/evidence/sp-ei-primary-review-20261105/position-attestations-common-base-20261105.json"
CENSUS_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json"
TYPO_DIR = ROOT / "docs/evidence/sp-ei-primary-review-20261105/typographic-package-v3-all"
TYPO_CANDIDATE = TYPO_DIR / "candidate.json"
TYPO_REVIEW = TYPO_DIR / "review-adapted.json"
TYPO_SAMPLE = TYPO_DIR / "sample.json"
TYPO_SOURCE_SIDECAR = ROOT / "data/manifests/uncoded/sp-eief-structured-v4-items.json"
CORRECTED_POSITION_REPORT = ROOT / "docs/evidence/sp-ei-primary-review-20261105/position-attestations-corrected-report.json"
SOURCE_PARTS = {
    "O eu, o outro e o nós": (20, 7, "O EU, O OUTRO E O NÓS"),
    "Corpo, gestos e movimentos": (15, 5, "CORPO, GESTOS E MOVIMENTOS"),
    "Traços, sons, cores e formas": (12, 4, "TRAÇOS, SONS. CORES E FORMAS"),
    "Escuta, fala, pensamento e imaginação": (27, 9, "ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO"),
    "Espaços, tempos, quantidades, relações e transformações": (22, 8, "ESPAÇOS, TEMPOS, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES"),
}
AGE_HEADERS = {
    "Bebês": "Bebês (Zero a 1 ano e 6 meses)",
    "Crianças Bem Pequenas": "Crianças Bem Pequenas (1 ano e 7 meses a 3 anos e 11 meses)",
    "Crianças Pequenas": "Crianças Pequenas (4 anos a 5 anos e 11 meses)",
}

sha = lambda value: hashlib.sha256(value).hexdigest()
canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    output_names = ("ei-progressive-census-delta-proposal-v8.json",
                    "ei-focused-in-memory-gate-report-v8.json")
    if any((OUT / name).exists() for name in output_names):
        raise SystemExit(f"immutable evidence outputs already exist in {OUT}")
    OUT.mkdir(exist_ok=True)

    pointer = read_json(POINTER_PATH)
    manifest_bytes = BASE_PATH.read_bytes()
    manifest = json.loads(manifest_bytes)
    if (sha(manifest_bytes) != BASE_SHA or pointer.get("id") != BASE_ID
            or pointer.get("sha256") != BASE_SHA or manifest.get("id") != BASE_ID):
        raise SystemExit("common-base pointer changed")
    if sha(PDF_PATH.read_bytes()) != SOURCE_SHA:
        raise SystemExit("EIEF primary source hash changed")

    position_draft = read_json(POSITION_DRAFT)
    portability = read_json(POSITION_PORTABILITY)
    census = read_json(CENSUS_PATH)
    typography = read_json(TYPO_DIR / "verification.json")
    typo_candidate = read_json(TYPO_CANDIDATE)
    typo_by_id = {row["item_id"]: row for row in typo_candidate["items"]}
    corrected_position_report = read_json(CORRECTED_POSITION_REPORT)
    corrected_positions_by_id = {
        row["item_id"]: row["sample_draft"]["position_attestation"]
        for row in corrected_position_report.get("items", [])
        if row.get("accepted") is True
    }
    if (typography.get("verified_items") != 6 or len(typo_by_id) != 6
            or len(corrected_positions_by_id) != 6
            or set(corrected_positions_by_id) != set(typo_by_id)):
        raise SystemExit("EI line-wrap package is not the expected six-item verified package")
    if (position_draft.get("manifest_sha256") != BASE_SHA
            or position_draft.get("source_sha256") != SOURCE_SHA
            or portability.get("manifest_sha256") != BASE_SHA
            or portability.get("source_sha256") != SOURCE_SHA
            or portability.get("verified_count") != 15
            or portability.get("failed_count") != 0
            or census.get("summary", {}).get("source_sha256") != SOURCE_SHA):
        raise SystemExit("one of the EI proposal, portability, or primary census pins changed")

    sys.path.insert(0, str(ROOT / "pipeline"))
    from release_check import read_checker_publication, load_sources
    from progressive_delivery import (_eligible_learning, _item_scopes,
                                      inspect_progressive, make_position_reviewer,
                                      make_typographic_reviewer)
    from progressive_literal_attestation import verify_literal_attestation
    from progressive_ocr import verify_derived_ocr
    from ingest import evidence_check
    from progressive_literal_text import exact_source_excerpt

    bundle = read_checker_publication(ROOT, BASE_PATH)
    inventory = load_sources()
    base_items = {item["id"]: item for item in bundle["items"]}
    current_source_items = [item for item in bundle["items"]
                            if item.get("source_id") == SOURCE_ID
                            and _eligible_learning(item)
                            and any(scope[0] == "SP" and scope[1] == "EI"
                                    for scope in _item_scopes(item))]
    if len({item["id"] for item in current_source_items}) != 96:
        raise SystemExit(f"expected 96 EI source learning records, found {len(current_source_items)}")

    positions_by_id = {}
    draft_by_id = {row["item_id"]: row for row in position_draft["items"]}
    proof_by_id = {row["item_id"]: row for row in portability["items"]}
    if len(draft_by_id) != 15 or len(proof_by_id) != 15:
        raise SystemExit("EI sample position package is not the expected 15 unique items")
    for item_id, row in draft_by_id.items():
        item = base_items.get(item_id)
        if (item is None or sha(canonical(item)) != row["preimage"].get("canonical_item_sha256")
                or sha(canonical(item)) != sha(canonical(row["preimage"].get("item")))):
            raise SystemExit(f"current common-base item preimage mismatch: {item_id}")
        proof = proof_by_id.get(item_id)
        if (not proof or proof.get("verifier_passed") is not True
                or not proof.get("position_attestation", {}).get("path")
                or not proof.get("position_attestation", {}).get("sha256")):
            raise SystemExit(f"missing current-base verified position attestation: {item_id}")
        proposed = row.get("proposed_positions")
        if not isinstance(proposed, list) or len(proposed) != 1:
            raise SystemExit(f"unexpected proposed positions: {item_id}")
        positions_by_id[item_id] = proposed
        # Keep positions unchanged unless the separately verified corrected
        # proof for a non-literal typographic sample binds the proposed value.
        if item_id in typo_by_id:
            item["positions"] = copy.deepcopy(proposed)

    typography_updates = []
    for item_id, correction in typo_by_id.items():
        item = base_items.get(item_id)
        if (item is None or item.get("source_id") != SOURCE_ID
                or sha(item["text"].encode("utf-8")) != correction.get("before_text_sha256")
                or correction.get("proposed_text_sha256") != sha(correction["proposed_text"].encode("utf-8"))):
            raise SystemExit(f"verified EI line-wrap correction preimage mismatch: {item_id}")
        item["text"] = correction["proposed_text"]
        typography_updates.append({
            "item_id": item_id,
            "before_text_sha256": correction["before_text_sha256"],
            "proposed_text_sha256": correction["proposed_text_sha256"],
            "proposed_text": correction["proposed_text"],
            "review_package_sha256": sha(TYPO_CANDIDATE.read_bytes()),
        })

    # Rebuild the independent EI item denominator from original-PDF labels,
    # then bind each exact code/page label to one common-base record.
    definition_tokens = [token for token in census.get("tokens", [])
                         if token.get("role") == "organizer_definition_label"
                         and str(token.get("part", "")).startswith("EI — ")]
    tokens_by_part_code = defaultdict(list)
    for token in definition_tokens:
        part = token["part"].removeprefix("EI — ")
        tokens_by_part_code[(part, token["token"])].append(token)
    if len(definition_tokens) != 96:
        raise SystemExit(f"primary PDF census expected 96 EI labels, found {len(definition_tokens)}")

    headers_by_page = defaultdict(list)
    for header in census.get("age_group_headers", []):
        if header.get("text") in AGE_HEADERS:
            headers_by_page[header["page"]].append(header)
    if not headers_by_page:
        raise SystemExit("primary census age-group table headers are missing")

    # The source tables continue across pages without repeating their headers.
    # Establish the EI01/EI02/EI03-to-age-column mapping where the original PDF
    # prints all three codes directly under the three age headings. Then carry
    # that ordered column identity through the primary census's continued rows.
    age_by_prefix = {}
    normalize_age_prefix = lambda value: value[:2] + value[2:4].replace("O", "0")
    row_by_part_page = defaultdict(list)
    for row in census.get("organizer_rows", []):
        if row.get("part", "").startswith("EI — "):
            row_by_part_page[(row["part"], row["page"])].append(row)
    for page, page_headers in headers_by_page.items():
        ordered_headers = sorted(page_headers, key=lambda h: h["bbox"][0])
        for token in definition_tokens:
            if token.get("page") != page or len(ordered_headers) != 3:
                continue
            columns = [i for i, header in enumerate(ordered_headers)
                       if abs(header["bbox"][0] - token["line_bbox"][0]) < 1.0]
            if len(columns) != 1:
                continue
            prefix = normalize_age_prefix(token["token"])
            age = ordered_headers[columns[0]]["text"]
            if prefix in age_by_prefix and age_by_prefix[prefix] != age:
                raise SystemExit(f"printed age heading conflicts for code prefix {prefix}")
            age_by_prefix[prefix] = age
    if set(age_by_prefix) != {"EI01", "EI02", "EI03"}:
        raise SystemExit(f"primary PDF did not bind all EI age code columns: {age_by_prefix}")

    item_by_part_age = defaultdict(list)
    seen_ids = set()
    for component, (expected_count, _, _) in SOURCE_PARTS.items():
        candidates = [item for item in current_source_items
                      if any(p.get("stage") == "EI" and p.get("component") == component
                             for p in item.get("positions", []) if isinstance(p, dict))]
        if len(candidates) != expected_count:
            raise SystemExit(f"base item count differs from primary census for {component}: {len(candidates)}")
        for item in candidates:
            code = item.get("code")
            found = tokens_by_part_code.get((component, code), [])
            evidence_pages = {e.get("page") for e in item.get("evidence", [])
                              if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                              and type(e.get("page")) is int}
            matched = [token for token in found if token.get("page") in evidence_pages]
            if len(found) != 1 or len(matched) != 1:
                raise SystemExit(f"primary code/page does not uniquely bind item {item['id']}")
            token = matched[0]
            page_rows = row_by_part_page.get((f"EI — {component}", token["page"]), [])
            source_rows = [row for row in page_rows if code in row.get("labels", [])]
            if len(source_rows) != 1:
                raise SystemExit(f"source row census does not uniquely locate code label: {item['id']}")
            source_row = source_rows[0]
            label_index = source_row["labels"].index(code)
            if len(source_row.get("label_x0", [])) != len(source_row["labels"]):
                raise SystemExit(f"source row lacks one x coordinate per code label: {item['id']}")
            page_x_values = sorted(x for row in page_rows for x in row.get("label_x0", []))
            page_x = []
            for x in page_x_values:
                if not page_x or x - page_x[-1][-1] >= 5.0:
                    page_x.append([x])
                else:
                    page_x[-1].append(x)
            page_x = [sum(cluster) / len(cluster) for cluster in page_x]
            source_x = source_row["label_x0"][label_index]
            column_matches = [i for i, cluster in enumerate(page_x) if abs(cluster - source_x) < 5.0]
            if (len(page_x) != 3 or len(column_matches) != 1
                    or abs(source_x - token["line_bbox"][0]) >= 1.0):
                raise SystemExit(f"source row column geometry does not bind code: {item['id']}")
            column_index = column_matches[0]
            normalized_prefix = normalize_age_prefix(code)
            code_column = int(normalized_prefix[2:4]) - 1
            if code_column != column_index:
                raise SystemExit(f"printed code prefix disagrees with source row column: {item['id']}")
            age_header = age_by_prefix[normalized_prefix]
            expected_position_age = AGE_HEADERS[age_header]
            pos = item.get("positions", [{}])[0]
            if pos.get("age_group", "").casefold() != expected_position_age.casefold():
                raise SystemExit(f"candidate age position differs from printed table column: {item['id']}")
            if item["id"] in seen_ids:
                raise SystemExit(f"duplicate current item binding: {item['id']}")
            seen_ids.add(item["id"])
            item_by_part_age[(component, age_header)].append(item)
    if seen_ids != {item["id"] for item in current_source_items}:
        raise SystemExit("primary census and current EI learning item sets differ")

    # Independently verify that every learning row is owned once by its
    # component/age stratum and that each of the 15 verified proposals samples
    # one such stratum.
    proposed_censuses = []
    for component, (expected_count, expected_per_age, heading) in SOURCE_PARTS.items():
        rows = [row for row in census.get("organizer_rows", [])
                if row.get("part") == f"EI — {component}"]
        pages = [row["page"] for row in rows]
        if not pages:
            raise SystemExit(f"primary organizer row range missing for {component}")
        start, end = min(pages), max(pages)
        units = []
        for age_header, exact_age in AGE_HEADERS.items():
            unit_items = item_by_part_age[(component, age_header)]
            if not unit_items:
                raise SystemExit(f"primary source has no learning items for {component} / {age_header}")
            headers = [h for h in census["age_group_headers"]
                       if h.get("text") == age_header and start <= h.get("page", 0) <= end]
            if not headers:
                raise SystemExit(f"source primary census lacks {age_header} header in {component}")
            header = min(headers, key=lambda h: h["page"])
            sample_hits = [item for item in unit_items if item["id"] in draft_by_id]
            if len(sample_hits) != 1:
                raise SystemExit(f"expected exactly one proposed sample in {component} / {age_header}")
            units.append({
                "label": f"{component} — {age_header}",
                "page_start": start, "page_end": end,
                "stratum": age_header,
                "expected_learning_count": len(unit_items),
                "item_ids": sorted(item["id"] for item in unit_items),
                "evidence_page": header["page"],
                "excerpt": age_header,
            })
        if sum(unit["expected_learning_count"] for unit in units) != expected_count:
            raise SystemExit(f"age strata do not sum to the expected denominator for {component}")
        proposed_censuses.append({
            "stage": "EI", "component": component,
            "artifact_sha256": SOURCE_SHA,
            "method": "independent-primary-pdf-code-column-age-stratum-census-v1",
            "reviewer": "agent:sp-ei-primary-census-review-20261105",
            "independent_of_extraction": True,
            "units": units,
        })

    inventory_by_id = {source["id"]: source for source in inventory}
    bundle_source_by_id = {source["id"]: source for source in bundle["sources"]}
    if SOURCE_ID not in inventory_by_id or SOURCE_ID not in bundle_source_by_id:
        raise SystemExit("EIEF source missing from current inventory or base")
    inventory_preimage = copy.deepcopy(inventory_by_id[SOURCE_ID])
    proposed_source = copy.deepcopy(inventory_preimage)
    proposed_source["progressive_census"] = copy.deepcopy(proposed_censuses)
    inventory_by_id[SOURCE_ID].update(copy.deepcopy(proposed_source))
    bundle_source_by_id[SOURCE_ID]["progressive_census"] = copy.deepcopy(proposed_censuses)

    samples = bundle.get("verification", {}).get("samples")
    if not isinstance(samples, list):
        raise SystemExit("base verification sample list missing")
    existing_by_id = defaultdict(list)
    for sample in samples:
        if isinstance(sample, dict) and sample.get("item_id") in draft_by_id:
            existing_by_id[sample["item_id"]].append(sample)
    sample_deltas = []
    for item_id, row in draft_by_id.items():
        if len(existing_by_id[item_id]) > 1:
            raise SystemExit(f"duplicate preexisting sample record for {item_id}")
        had_existing = bool(existing_by_id[item_id])
        sample_preimage_hash = sha(canonical(existing_by_id[item_id][0])) if had_existing else None
        item = base_items[item_id]
        proof = corrected_positions_by_id[item_id] if item_id in typo_by_id else None
        sample = (existing_by_id[item_id][0] if had_existing
                  else {"actor_id": "curriculos-abertos:deterministic-page-check",
                        "actor_type": "automated", "artifact_sha256": SOURCE_SHA,
                        "code": item["code"], "component": row["proposed_positions"][0]["component"],
                        "extraction_flags": [], "item_id": item_id,
                        "literal_text_in_page": item_id not in typo_by_id,
                        "method": "stratified-hash-first-last-v1",
                        "scope": "Primary-PDF literal sample selected for EI component and age-group strata.",
                        "source_id": SOURCE_ID, "stage": "EI", "uf": "SP"})
        page_candidates = [e["page"] for e in item.get("evidence", [])
                           if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                           and e.get("evidence_role") != "code_locator" and type(e.get("page")) is int]
        if not page_candidates:
            raise SystemExit(f"sample item has no body evidence page: {item_id}")
        sample["page"] = page_candidates[0]
        sample["text_sha256"] = sha(item["text"].encode("utf-8"))
        if item_id in typo_by_id:
            sample["position_attestation"] = copy.deepcopy(proof)
            sample["literal_text_in_page"] = False
            sample["typographic_equivalence"] = {
                "version": "reviewed-ei-line-wrap-spans/1",
                "candidate": {"path": str(TYPO_CANDIDATE.relative_to(ROOT)),
                              "sha256": sha(TYPO_CANDIDATE.read_bytes())},
                "review": {"path": str(TYPO_REVIEW.relative_to(ROOT)),
                           "sha256": sha(TYPO_REVIEW.read_bytes())},
                "sample": {"path": str(TYPO_SAMPLE.relative_to(ROOT)),
                           "sha256": sha(TYPO_SAMPLE.read_bytes())},
                "source_sidecar": {"path": str(TYPO_SOURCE_SIDECAR.relative_to(ROOT)),
                                   "sha256": sha(TYPO_SOURCE_SIDECAR.read_bytes())},
                "component_census": {"path": str(CENSUS_PATH.relative_to(ROOT)),
                                     "sha256": sha(CENSUS_PATH.read_bytes())},
            }
        sample.setdefault("artifact_sha256", SOURCE_SHA)
        sample.setdefault("source_id", SOURCE_ID)
        sample.setdefault("uf", "SP")
        sample.setdefault("stage", "EI")
        sample.setdefault("component", row["proposed_positions"][0]["component"])
        if not had_existing:
            samples.append(sample)
        sample_deltas.append({
            "item_id": item_id,
            "sample_preimage_sha256": sample_preimage_hash,
            "sample_sha256": sha(canonical(sample)),
            "sample_is_typographic": item_id in typo_by_id,
            "text_sha256": sample["text_sha256"],
            "page": sample["page"],
            "position_attestation": copy.deepcopy(proof),
            "stratum": next(unit["stratum"] for c in proposed_censuses
                            for unit in c["units"] if item_id in unit["item_ids"]),
        })

    # Use the same evidence callbacks as the progressive evaluator. This is an
    # in-memory inspection of proposed deltas, not a candidate or release run.
    from ingest import ROOT as INGEST_ROOT
    from distribution import canonical as _canonical
    from progressive_literal_text import exact_sample_fragments
    from progressive_literal_attestation import verify_literal_attestation

    with pymupdf.open(PDF_PATH) as pdf:
        page_cache = {}
        def literal_reviewer(item, source):
            try:
                pages = []
                for evidence in item.get("evidence", []):
                    page_no = evidence.get("page")
                    if type(page_no) is not int or not 1 <= page_no <= len(pdf):
                        return False
                    if page_no not in page_cache:
                        page_cache[page_no] = pdf[page_no - 1].get_text("text")
                    pages.append({"page": page_no, "text": page_cache[page_no]})
                extracted = {"source_id": source["id"], "sha256": source["sha256"],
                             "pages": pages,
                             "source_text_decoding": source.get("glyph_replacements", []),
                             "source_native_text_order": source.get("native_text_order"),
                             "source_native_text_order_pages": source.get("native_text_order_pages")}
                if not evidence_check(item, extracted, pdf):
                    return False
                page_by_number = {page["page"]: page["text"] for page in pages}
                return all(exact_source_excerpt(e, page_by_number.get(e.get("page")), pdf)
                           for e in item.get("evidence", [])
                           if isinstance(e, dict) and e.get("evidence_role") != "code_locator")
            except Exception:
                return False

        def census_reviewer(source, unit):
            try:
                page_no = unit["evidence_page"]
                if source["id"] != SOURCE_ID or not 1 <= page_no <= len(pdf):
                    return False
                page_text = pdf[page_no - 1].get_text("text")
                return " ".join(unit["excerpt"].split()) in " ".join(page_text.split())
            except Exception:
                return False

        def inspect_proposal():
            return inspect_progressive(
            bundle, inventory, required_ufs=("SP",),
            literal_reviewer=literal_reviewer,
            census_evidence_reviewer=census_reviewer,
            typographic_sample_reviewer=make_typographic_reviewer(ROOT),
            literal_attestation_reviewer=lambda item, source, sample:
                verify_literal_attestation(ROOT, item, source, sample),
            position_reviewer=make_position_reviewer(ROOT),
            ocr_evidence_reviewer=lambda item, source, evidence:
                verify_derived_ocr(ROOT, item, source, evidence),
        )

        result = inspect_proposal()
        eligible_ids = {item["id"] for item in current_source_items}
        draft_ids = set(draft_by_id)
        superseded_error_ids = {error.get("item_id") for error in result["errors"]
                                if error.get("item_id") in eligible_ids
                                and error.get("item_id") not in draft_ids}
        original_samples = bundle.get("verification", {}).get("samples", [])
        superseded_samples = [sample for sample in original_samples
                              if isinstance(sample, dict)
                              and sample.get("item_id") in superseded_error_ids]
        if superseded_error_ids:
            bundle["verification"]["samples"] = [sample for sample in samples
                                                   if not (isinstance(sample, dict)
                                                           and sample.get("item_id") in superseded_error_ids)]
            result = inspect_proposal()

    target_scopes = [row for row in result["scope_readiness"]
                     if row.get("uf") == "SP" and row.get("stage") == "EI"]
    if len(target_scopes) != 5:
        raise SystemExit(f"expected 5 EI component scopes in focused evaluation, found {len(target_scopes)}")

    sp_item_ids = {item["id"] for item in bundle["items"]
                   if _eligible_learning(item)
                   and any(scope[0] == "SP" for scope in _item_scopes(item))}
    sp_scope_readiness = [row for row in result["scope_readiness"] if row.get("uf") == "SP"]
    relevant_errors = [error for error in result["errors"]
                       if error.get("uf") == "SP" or error.get("item_id") in sp_item_ids]
    relevant_pending = [row for row in result["pending"]
                        if row.get("uf") == "SP" or row.get("item_id") in sp_item_ids]
    focused_gate = {
        "progressive_ready_scopes": result["progressive_ready_scopes"],
        "required_scopes": result["required_scopes"],
        "sp_scope_readiness": sp_scope_readiness,
        "target_ei_scopes": target_scopes,
        "errors_relevant_to_sp": relevant_errors,
        "pending_relevant_to_sp": relevant_pending,
        "sample_revalidations": [r for r in result["sample_revalidations"]
                                  if r.get("item_id") in draft_by_id],
        "excluded_global_error_count": len(result["errors"]) - len(relevant_errors),
        "excluded_global_pending_count": len(result["pending"]) - len(relevant_pending),
        "scope": "SP-only scope projection from inspect_progressive; national coverage remains outside this report.",
    }
    delta = {
        "schema": "sp-ei-progressive-census-delta/1",
        "status": "proposed_uninstalled",
        "candidate": BASE_ID, "manifest_sha256": BASE_SHA,
        "source_id": SOURCE_ID, "source_sha256": SOURCE_SHA,
        "source_preimage_sha256": sha(canonical(inventory_preimage)),
        "primary_census_sha256": sha(CENSUS_PATH.read_bytes()),
        "position_draft_sha256": sha(POSITION_DRAFT.read_bytes()),
        "position_portability_sha256": sha(POSITION_PORTABILITY.read_bytes()),
        "eligible_learning_record_count": len(current_source_items),
        "independent_primary_label_count": len(definition_tokens),
        "proposed_progressive_census": proposed_censuses,
        "proposed_position_updates": [
            {"item_id": item_id,
             "current_item_sha256": row["preimage"]["canonical_item_sha256"],
             "current_positions_sha256": sha(canonical(row["current_positions"])),
             "proposed_positions_sha256": sha(canonical(row["proposed_positions"])),
             "proposed_positions": row["proposed_positions"]}
            for item_id, row in sorted(draft_by_id.items()) if item_id in typo_by_id],
        "sample_additions_or_updates": sample_deltas,
        "superseded_legacy_sample_records": [
            {"item_id": sample["item_id"], "sample_sha256": sha(canonical(sample)),
             "reason": "The retained legacy sample fails the current source evidence check; every EI age stratum is covered by the replacement, independently reviewed sample set."}
            for sample in superseded_samples],
        "proposed_typographic_text_updates": typography_updates,
        "focused_in_memory_gate": focused_gate,
        "preconditions": [
            "Reconfirm current base, 96 primary PDF label-to-item bindings, and exact source hash before integration.",
            "Install only after the sample artifacts and position updates are applied together through a reversible successor delta.",
            "Re-run the complete progressive gate on the exact successor; this focused EI evaluation is not SP acceptance.",
        ],
        "limits": [
            "This report evaluates proposed changes in memory against the common-base preimages; no manifest, shard, inventory, publication, or default changed.",
            "It covers only the five EI scopes and cannot establish EF, EM, or SP 1/27 readiness.",
            "Source census rows describe the complete learning statement units and age-group table columns; the gate does not certify human pedagogical review or integral reconciliation.",
        ],
    }
    delta_path = OUT / "ei-progressive-census-delta-proposal-v8.json"
    gate_path = OUT / "ei-focused-in-memory-gate-report-v8.json"
    delta["focused_in_memory_gate_canonical_sha256"] = sha(canonical(delta["focused_in_memory_gate"]))
    delta_path.write_text(json.dumps(delta, ensure_ascii=False, indent=2) + "\n")
    gate_path.write_text(json.dumps(delta["focused_in_memory_gate"], ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "status": delta["status"],
        "base": BASE_ID,
        "manifest_sha256": BASE_SHA,
        "eligible_records": len(current_source_items),
        "primary_labels": len(definition_tokens),
        "proposed_scope_census_units": sum(len(c["units"]) for c in proposed_censuses),
        "proposed_sample_updates": len(sample_deltas),
        "ei_scopes": [{"component": row["component"], "items": row["item_count"],
                        "ready": row["progressive_ready"], "issues": row["issues"],
                        "census_issues": row["census_issues"],
                        "missing_sample_sources": row["missing_sample_source_ids"]}
                       for row in target_scopes],
        "scope_ready_after_delta": sum(row["progressive_ready"] for row in target_scopes),
        "gate_report": str(gate_path.relative_to(ROOT)),
        "delta_proposal": str(delta_path.relative_to(ROOT)),
        "base_mutated": False,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
