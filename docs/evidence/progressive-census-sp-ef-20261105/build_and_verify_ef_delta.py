#!/usr/bin/env python3
"""Prepare an inert, source-led EF census/sample delta against the common base."""
from __future__ import annotations

import copy
import hashlib
import json
import re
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
RECEIPT_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/sp-curriculo-eief-isbn-whole-source-receipt.json"
WHOLE_VERIFY_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/sp-curriculo-eief-isbn-whole-source-verification.json"
INDEPENDENT_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/independent-verification.json"
PRIMARY_CENSUS_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json"
PRIMARY_LISTS_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/primary-census-lists.json"
UNCODED_SIDECAR_PATH = ROOT / "data/manifests/uncoded/sp-eief-structured-v4-items.json"
CORE_SCOPES = {
    "Arte": {"codes": 217, "competencies": 9, "competency_page": 156,
             "competency_heading": "Competências Específicas de Arte para o Ensino Fundamental"},
    "Ciências": {"codes": 141, "competencies": 0, "competency_page": None,
                 "competency_heading": None},
    "Educação Física": {"codes": 148, "competencies": 10, "competency_page": 184,
                         "competency_heading": "Competências Específicas de Educação Física para o Ensino Fundamental"},
    "Ensino Religioso": {"codes": 63, "competencies": 6, "competency_page": 382,
                         "competency_heading": "Competências Específicas de Ensino Religioso para o Ensino Fundamental"},
    "Geografia": {"codes": 213, "competencies": 7, "competency_page": 311,
                  "competency_heading": "Competências Específicas de Geografia para Ensino Fundamental"},
    "História": {"codes": 180, "competencies": 9, "competency_page": 343,
                 "competency_heading": "Competências Específicas de História para o Ensino Fundamental"},
    "Língua Inglesa": {"codes": 88, "competencies": 6, "competency_page": 208,
                       "competency_heading": "Competências Específicas de Língua Inglesa para o Ensino Fundamental"},
    "Língua Portuguesa": {"codes": 576, "competencies": 10, "competency_page": 73,
                          "competency_heading": "Competências Específicas de Língua Portuguesa para o Ensino Fundamental"},
    "Matemática": {"codes": 265, "competencies": 8, "competency_page": 222,
                   "competency_heading": "Competências Específicas de Matemática para o Ensino Fundamental"},
}

sha = lambda value: hashlib.sha256(value).hexdigest()
canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")
normalize_code = lambda value: re.sub(r"[^A-Z0-9]", "", str(value).upper())
compact_text = lambda value: " ".join(str(value).split())


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    output_names = ("ef-progressive-census-delta-proposal-v4.json",
                    "ef-focused-in-memory-gate-report-v4.json")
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

    receipt_bytes = RECEIPT_PATH.read_bytes()
    receipt = json.loads(receipt_bytes)
    receipt_verification = read_json(WHOLE_VERIFY_PATH)
    independent = read_json(INDEPENDENT_PATH)
    primary = read_json(PRIMARY_CENSUS_PATH)
    primary_lists = read_json(PRIMARY_LISTS_PATH)
    if (receipt.get("source_id") != SOURCE_ID or receipt.get("artifact_sha256") != SOURCE_SHA
            or receipt.get("findings") or receipt.get("pending_parts")
            or independent.get("source_id") != SOURCE_ID
            or independent.get("artifact_sha256") != SOURCE_SHA
            or independent.get("passed") is not True
            or independent.get("records_verified") != independent.get("records")
            or independent.get("all_negatives_rejected") is not True
            or receipt_verification.get("receipt_sha256") != sha(receipt_bytes)
            or receipt_verification.get("production_incorporation_verified") is not False
            or primary.get("summary", {}).get("source_sha256") != SOURCE_SHA
            or primary_lists.get("artifact_sha256") != SOURCE_SHA):
        raise SystemExit("whole-source or independent primary-PDF verification pins changed")

    sys.path.insert(0, str(ROOT / "pipeline"))
    from release_check import read_checker_publication, load_sources
    from progressive_delivery import (_eligible_learning, _item_scopes,
                                      inspect_progressive, make_position_reviewer,
                                      make_typographic_reviewer)
    from progressive_literal_attestation import verify_literal_attestation
    from progressive_ocr import verify_derived_ocr
    from ingest import evidence_check
    from progressive_literal_text import exact_source_excerpt, exact_sample_fragments, _WORD_WRAP

    bundle = read_checker_publication(ROOT, BASE_PATH)
    inventory = load_sources()
    base_items = {item["id"]: item for item in bundle["items"]}
    source = next((row for row in inventory if row.get("id") == SOURCE_ID), None)
    bundle_source = next((row for row in bundle.get("sources", []) if row.get("id") == SOURCE_ID), None)
    if source is None or bundle_source is None:
        raise SystemExit("current EIEF source missing from inventory or common-base manifest")

    receipt_parts = {part["name"]: part for part in receipt.get("parts", [])}
    checks_by_scope = {}
    primary_rows = defaultdict(list)
    for row in primary.get("organizer_rows", []):
        primary_rows[(row.get("part"), row.get("page"))].append(row)
    code_tokens = defaultdict(list)
    for token in primary.get("tokens", []):
        if token.get("role") == "organizer_definition_label":
            code_tokens[(token.get("part"), normalize_code(token.get("token")))].append(token)

    eligible_by_scope = defaultdict(list)
    all_current_ef = []
    for item in bundle["items"]:
        if item.get("source_id") != SOURCE_ID or not _eligible_learning(item):
            continue
        for scope in _item_scopes(item):
            uf, stage, component = scope
            if uf == "SP" and stage == "EF" and component in CORE_SCOPES:
                eligible_by_scope[component].append(item)
                all_current_ef.append(item)
    if len(CORE_SCOPES) != 9:
        raise SystemExit("EF declared core scope count changed")

    # Verify the current candidate's entire EF learning denominator against
    # the independent whole-source receipt, including the exact current text.
    current_by_id = {item["id"]: item for item in all_current_ef}
    if len(current_by_id) != len(all_current_ef):
        raise SystemExit("duplicate candidate item counted in multiple core EF scopes")
    positions_by_id = {}
    item_part_by_id = {}
    code_counts = Counter()
    competency_counts = Counter()
    code_bindings = []
    year_groups = defaultdict(list)
    competency_groups = defaultdict(list)
    for component, specification in CORE_SCOPES.items():
        part_name = f"EF — {component}"
        part = receipt_parts.get(part_name)
        if not part:
            raise SystemExit(f"whole-source receipt lacks core EF part {part_name}")
        check_by_id = {check["item_id"]: check for check in part.get("item_checks", [])}
        checks_by_scope[component] = check_by_id
        items = eligible_by_scope.get(component, [])
        if not items:
            raise SystemExit(f"current candidate has no eligible learning records for {component}")
        for item in items:
            check = check_by_id.get(item["id"])
            if (not check or check.get("text_sha256") != sha(item["text"].encode("utf-8"))
                    or not check.get("evidence")):
                raise SystemExit(f"current EF ID/text/evidence does not bind to whole-source receipt: {item['id']}")
            positions = [p for p in item.get("positions", []) if isinstance(p, dict)
                         and p.get("stage") == "EF" and p.get("component") == component]
            if len(positions) != 1:
                raise SystemExit(f"current EF item lacks one unique component position: {item['id']}")
            position = positions[0]
            positions_by_id[item["id"]] = position
            item_part_by_id[item["id"]] = component
            year_label = position.get("year_label")
            if year_label:
                evs = [e for e in position.get("position_evidence", [])
                       if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                       and isinstance(e.get("excerpt"), str) and e["excerpt"].strip()
                       and type(e.get("page")) is int]
                matching = [e for e in evs if compact_text(e["excerpt"]) == compact_text(year_label)]
                if len(matching) != 1:
                    raise SystemExit(f"source same-row year evidence missing/ambiguous: {item['id']}")
                year_groups[(component, year_label)].append(item)
            else:
                if position.get("position_origin") != "explicit_original_competency_list_heading":
                    raise SystemExit(f"unstratified EF learning item is not an explicit competency: {item['id']}")
                if not any(e.get("section") == "Numbered competency list"
                           for e in check["evidence"] if isinstance(e, dict)):
                    raise SystemExit(f"unstratified EF item is not receipt-bound to a competency list: {item['id']}")
                competency_groups[component].append(item)
            if item.get("code"):
                code_counts[component] += 1
                page_evidence = {e.get("page") for e in item.get("evidence", [])
                                 if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                                 and e.get("evidence_role") == "code_locator"}
                normalized = normalize_code(item["code"])
                matches = [token for token in code_tokens.get((part_name, normalized), [])
                           if token.get("page") in page_evidence]
                if len(matches) != 1:
                    raise SystemExit(f"current printed code has no unique primary-census binding: {item['id']}")
                code_bindings.append({"item_id": item["id"], "code": item["code"],
                                      "page": matches[0]["page"], "token": matches[0]["token"]})
            else:
                competency_counts[component] += 1
        if len(check_by_id) < len(items):
            raise SystemExit(f"receipt preimage unexpectedly smaller than current scope for {component}")

        if code_counts[component] != specification["codes"]:
            raise SystemExit(f"code definition count differs from independent primary source for {component}")
        if competency_counts[component] != specification["competencies"]:
            raise SystemExit(f"specific competency count differs from independent primary source for {component}")

        competency_items = competency_groups[component]
        if specification["competencies"]:
            if len(competency_items) != specification["competencies"]:
                raise SystemExit(f"specific competency item set mismatch for {component}")
            heading_page = specification["competency_page"]
            heading = specification["competency_heading"]
            census_list = next((row for row in primary_lists.get("competency_lists", [])
                                if row.get("heading_page") == heading_page), None)
            list_pages = census_list.get("pages", []) if census_list else []
            if (not census_list or census_list.get("items") != specification["competencies"]
                    or not list_pages or list_pages[0] != heading_page
                    or any(not isinstance(page, int) for page in list_pages)):
                raise SystemExit(f"independent competency list count/location mismatch for {component}")
            if not check_by_id or not all(
                    any(e.get("page") in list_pages for e in
                        check_by_id[item["id"]]["evidence"] if isinstance(e, dict))
                    for item in competency_items):
                raise SystemExit(f"candidate competency list evidence does not bind heading page for {component}")

    # Confirm the aggregate source-level denoms match the independent source
    # reconstruction and protect the seven area-level competencies from being
    # silently reassigned to a component scope.
    if sum(code_counts.values()) != independent.get("verified_by_check", {}).get("O2_ef_skills"):
        raise SystemExit("candidate EF code definition total differs from independent source reconstruction")
    if sum(competency_counts.values()) != 65:
        raise SystemExit("candidate core EF specific competency total differs from nine component lists")

    census_by_scope = {}
    for component, specification in CORE_SCOPES.items():
        units = []
        component_items = eligible_by_scope[component]
        for (group_component, year_label), items in sorted(
                ((key, value) for key, value in year_groups.items() if key[0] == component),
                key=lambda row: (min(positions_by_id[i["id"]].get("years") or [99] for i in row[1]), row[0][1])):
            item_ids = sorted(item["id"] for item in items)
            anchor_options = []
            for item in items:
                position = positions_by_id[item["id"]]
                for evidence in position.get("position_evidence", []):
                    if (isinstance(evidence, dict) and evidence.get("source_id") == SOURCE_ID
                            and evidence.get("excerpt") == year_label):
                        anchor_options.append((evidence["page"], item["id"], evidence))
            if not anchor_options:
                raise SystemExit(f"missing source year-column anchor for {component} / {year_label}")
            anchor_options.sort(key=lambda row: (row[0], row[1]))
            anchor_page, _, anchor = anchor_options[0]
            pages = sorted({e["page"] for item in items for e in item.get("evidence", [])
                            if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                            and type(e.get("page")) is int}
                           | {evidence["page"] for item in items
                              for evidence in positions_by_id[item["id"]].get("position_evidence", [])
                              if isinstance(evidence, dict) and evidence.get("source_id") == SOURCE_ID
                              and type(evidence.get("page")) is int})
            units.append({
                "label": f"EF — {component} — {year_label}",
                "page_start": min(pages), "page_end": max(pages),
                "stratum": year_label, "expected_learning_count": len(item_ids),
                "item_ids": item_ids, "evidence_page": anchor_page,
                "excerpt": anchor["excerpt"],
                "primary_position_anchor": {"source_id": SOURCE_ID, "page": anchor_page,
                                             "bbox": anchor.get("bbox"), "excerpt": anchor["excerpt"],
                                             "item_id": next(i for i in item_ids if i == anchor_options[0][1]),
                                             "method": anchor.get("method")},
            })
        competency_items = competency_groups[component]
        if competency_items:
            heading_page = specification["competency_page"]
            heading = specification["competency_heading"]
            item_ids = sorted(item["id"] for item in competency_items)
            pages = sorted({heading_page} | {e["page"] for item in competency_items for e in item.get("evidence", [])
                            if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                            and type(e.get("page")) is int})
            units.append({
                "label": f"EF — {component} — competências específicas",
                "page_start": min(pages), "page_end": max(pages),
                "stratum": "Competências específicas", "expected_learning_count": len(item_ids),
                "item_ids": item_ids, "evidence_page": heading_page, "excerpt": heading,
                "primary_position_anchor": {"source_id": SOURCE_ID, "page": heading_page,
                                             "excerpt": heading, "method": "primary-census-numbered-competency-heading-v1"},
            })
        assigned = [item_id for unit in units for item_id in unit["item_ids"]]
        if len(assigned) != len(set(assigned)) or set(assigned) != {item["id"] for item in component_items}:
            raise SystemExit(f"year/competency census does not partition all current items for {component}")
        census_by_scope[component] = {
            "stage": "EF", "component": component, "artifact_sha256": SOURCE_SHA,
            "method": "independent-whole-source-receipt-plus-primary-year-cell-census-v1",
            "reviewer": "agent:sp-ef-primary-census-review-20261105",
            "independent_of_extraction": True,
            "units": units,
        }

    # Bind every current scope item and documentary position to the exact PDF
    # using existing item evidence. Select a deterministic literal sample from
    # each primary-document stratum.
    from progressive_literal_text import exact_source_excerpt
    from ingest import ROOT as INGEST_ROOT  # noqa: F401
    page_cache = {}
    uncoded_sidecar_bytes = UNCODED_SIDECAR_PATH.read_bytes()
    uncoded_sidecar = json.loads(uncoded_sidecar_bytes)
    uncoded_by_id = {
        f"ca:{SOURCE_ID}:section:{row.get('key')}": row
        for row in uncoded_sidecar.get("items", [])
    }

    def preserved_uncoded_competency_wrap(item, unit, component):
        """Permit exact source-line fragments when the flattened item preserves a line-end hyphen."""
        raw = uncoded_by_id.get(item.get("id"))
        fragments = [e.get("excerpt") for e in item.get("evidence", [])
                     if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                     and e.get("evidence_role") != "code_locator"]
        fold = lambda value: " ".join(value.split())
        positions = [p for p in item.get("positions", [])
                     if p.get("stage") == "EF" and p.get("component") == component]
        return bool(
            unit.get("stratum") == "Competências específicas"
            and item.get("code") is None and raw is not None
            and raw.get("text") == item.get("text") and raw.get("code") is None
            and fragments and all(isinstance(x, str) and x.strip() and not _WORD_WRAP.search(x) for x in fragments)
            and _WORD_WRAP.search(item.get("text", ""))
            and fold(" ".join(fragments)) == fold(item.get("text", ""))
            and len(positions) == 1
            and positions[0].get("position_origin") == "explicit_original_competency_list_heading"
        )

    with pymupdf.open(PDF_PATH) as pdf:
        def literal_reviewer(item, candidate_source):
            try:
                pages = []
                for evidence in item.get("evidence", []):
                    page_no = evidence.get("page")
                    if type(page_no) is not int or not 1 <= page_no <= len(pdf):
                        return False
                    if page_no not in page_cache:
                        page_cache[page_no] = pdf[page_no - 1].get_text("text")
                    pages.append({"page": page_no, "text": page_cache[page_no]})
                extracted = {"source_id": candidate_source["id"], "sha256": candidate_source["sha256"],
                             "pages": pages,
                             "source_text_decoding": candidate_source.get("glyph_replacements", []),
                             "source_native_text_order": candidate_source.get("native_text_order"),
                             "source_native_text_order_pages": candidate_source.get("native_text_order_pages")}
                if not evidence_check(item, extracted, pdf):
                    return False
                by_page = {page["page"]: page["text"] for page in pages}
                return all(exact_source_excerpt(e, by_page.get(e.get("page")), pdf)
                           for e in item.get("evidence", []) if isinstance(e, dict))
            except Exception:
                return False

        def census_reviewer(candidate_source, unit):
            try:
                page_no = unit["evidence_page"]
                if candidate_source["id"] != SOURCE_ID or not 1 <= page_no <= len(pdf):
                    return False
                page_text = pdf[page_no - 1].get_text("text")
                return compact_text(unit["excerpt"]) in compact_text(page_text)
            except Exception:
                return False

        proposed_samples = []
        sample_provenance = []
        eligible_ids = {item["id"] for item in all_current_ef}
        for component, census in census_by_scope.items():
            for unit in census["units"]:
                item_ids = set(unit["item_ids"])
                options = sorted((current_by_id[item_id] for item_id in item_ids),
                                 key=lambda item: (sha(item["id"].encode("utf-8")), item["id"]))
                chosen = None
                for item in options:
                    preserve_wrap = preserved_uncoded_competency_wrap(item, unit, component)
                    if not (exact_sample_fragments(item) or preserve_wrap) or not literal_reviewer(item, source):
                        continue
                    body_pages = [e["page"] for e in item.get("evidence", [])
                                  if isinstance(e, dict) and e.get("source_id") == SOURCE_ID
                                  and e.get("evidence_role") != "code_locator" and type(e.get("page")) is int]
                    if not body_pages:
                        continue
                    chosen = (item, body_pages[0])
                    break
                if chosen is None:
                    raise SystemExit(f"no literal, exact source sample found in {component} / {unit['stratum']}")
                item, sample_page = chosen
                sample = {
                    "actor_id": "curriculos-abertos:deterministic-page-check",
                    "actor_type": "automated", "artifact_sha256": SOURCE_SHA,
                    "code": item.get("code"), "component": component,
                    "extraction_flags": [], "item_id": item["id"],
                    "literal_text_in_page": not preserve_wrap,
                    "method": "stratified-hash-first-last-v1",
                    "scope": "Primary-PDF sample selected deterministically from the exact EF component and printed year/competency stratum.",
                    "source_id": SOURCE_ID, "stage": "EF", "uf": "SP",
                    "page": sample_page,
                    "text_sha256": sha(item["text"].encode("utf-8")),
                    "year_stratum": unit["stratum"],
                }
                if preserve_wrap:
                    raw = uncoded_by_id[item["id"]]
                    source_evidence = [e for e in raw.get("evidence", [])
                                       if e.get("source_id") == SOURCE_ID
                                       and type(e.get("page")) is int
                                       and isinstance(e.get("excerpt"), str) and e["excerpt"].strip()]
                    sample["typographic_equivalence"] = {
                        "version": "preserved-uncoded-competency-line-wrap/1",
                        "item_id": item["id"],
                        "pdf_sha256": SOURCE_SHA,
                        "source_sidecar_sha256": sha(uncoded_sidecar_bytes),
                        "text_sha256": sample["text_sha256"],
                        "source_evidence": source_evidence,
                        "position_origin": "explicit_original_competency_list_heading",
                        "decision": "Preserve the exact flattened source text; do not join, remove, or reinterpret line-end hyphens.",
                    }
                proposed_samples.append(sample)
                sample_provenance.append({"item_id": item["id"], "component": component,
                                          "stratum": unit["stratum"], "page": sample_page,
                                          "sample_sha256": sha(canonical(sample)),
                                          "text_sha256": sample["text_sha256"]})

        base_samples = copy.deepcopy(bundle.get("verification", {}).get("samples", []))
        verification = bundle.setdefault("verification", {})
        samples = verification.setdefault("samples", [])
        samples.extend(copy.deepcopy(proposed_samples))
        inventory_by_id = {row["id"]: row for row in inventory}
        bundle_source_by_id = {row["id"]: row for row in bundle["sources"]}
        inventory_preimage = copy.deepcopy(inventory_by_id[SOURCE_ID])
        proposed_censuses = [census_by_scope[name] for name in sorted(census_by_scope)]
        inventory_by_id[SOURCE_ID]["progressive_census"] = copy.deepcopy(proposed_censuses)
        bundle_source_by_id[SOURCE_ID]["progressive_census"] = copy.deepcopy(proposed_censuses)

        def inspect_proposal():
            return inspect_progressive(
                bundle, inventory, required_ufs=("SP",), literal_reviewer=literal_reviewer,
                census_evidence_reviewer=census_reviewer,
                typographic_sample_reviewer=make_typographic_reviewer(ROOT),
                literal_attestation_reviewer=lambda item, candidate_source, sample:
                    verify_literal_attestation(ROOT, item, candidate_source, sample),
                position_reviewer=make_position_reviewer(ROOT),
                ocr_evidence_reviewer=lambda item, candidate_source, evidence:
                    verify_derived_ocr(ROOT, item, candidate_source, evidence),
            )

        result = inspect_proposal()
        legacy_error_ids = {error.get("item_id") for error in result["errors"]
                            if error.get("item_id") in eligible_ids}
        legacy_sample_ids = {sample.get("item_id") for sample in base_samples
                             if isinstance(sample, dict) and sample.get("item_id") in legacy_error_ids}
        superseded_samples = [sample for sample in base_samples
                              if isinstance(sample, dict) and sample.get("item_id") in legacy_sample_ids]
        if legacy_sample_ids:
            verification["samples"] = [sample for sample in base_samples
                                       if not (isinstance(sample, dict)
                                               and sample.get("item_id") in legacy_sample_ids)]
            verification["samples"].extend(copy.deepcopy(proposed_samples))
            result = inspect_proposal()

    target_scopes = [row for row in result["scope_readiness"]
                     if row.get("uf") == "SP" and row.get("stage") == "EF"
                     and row.get("component") in CORE_SCOPES]
    if len(target_scopes) != 9:
        raise SystemExit(f"expected 9 EF core scopes in focused evaluation, found {len(target_scopes)}")
    if sum(len(row["units"]) for row in census_by_scope.values()) != len(sample_provenance):
        raise SystemExit("one sample per independent source census unit was not produced")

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
        "target_ef_scopes": target_scopes,
        "errors_relevant_to_sp": relevant_errors,
        "pending_relevant_to_sp": relevant_pending,
        "sample_revalidations": [r for r in result["sample_revalidations"]
                                  if r.get("item_id") in {sample["item_id"] for sample in proposed_samples}],
        "excluded_global_error_count": len(result["errors"]) - len(relevant_errors),
        "excluded_global_pending_count": len(result["pending"]) - len(relevant_pending),
        "scope": "SP-only scope projection from inspect_progressive; national coverage remains outside this report.",
    }
    delta = {
        "schema": "sp-ef-progressive-census-delta/1",
        "status": "proposed_uninstalled",
        "candidate": BASE_ID, "manifest_sha256": BASE_SHA,
        "source_id": SOURCE_ID, "source_sha256": SOURCE_SHA,
        "source_preimage_sha256": sha(canonical(inventory_preimage)),
        "whole_source_receipt_sha256": sha(receipt_bytes),
        "whole_source_verification_sha256": sha(WHOLE_VERIFY_PATH.read_bytes()),
        "independent_pdf_verification_sha256": sha(INDEPENDENT_PATH.read_bytes()),
        "primary_census_sha256": sha(PRIMARY_CENSUS_PATH.read_bytes()),
        "primary_lists_sha256": sha(PRIMARY_LISTS_PATH.read_bytes()),
        "eligible_learning_record_count": len(all_current_ef),
        "code_definition_count": sum(code_counts.values()),
        "specific_component_competency_count": sum(competency_counts.values()),
        "code_definition_counts_by_component": dict(code_counts),
        "specific_component_competency_counts_by_component": dict(competency_counts),
        "source_code_bindings": code_bindings,
        "proposed_progressive_census": proposed_censuses,
        "sample_additions": sample_provenance,
        "superseded_legacy_sample_records": [
            {"item_id": sample["item_id"], "sample_sha256": sha(canonical(sample)),
             "reason": "The retained legacy sample failed the current literal/position anchor check; each printed year or competency stratum has a replacement sample validated against the pinned primary PDF."}
            for sample in superseded_samples],
        "focused_in_memory_gate": focused_gate,
        "preconditions": [
            "Reconfirm common-base identity and the exact source, receipt, independent-verifier, and primary-census hashes before integration.",
            "Apply the source census, sample additions, and legacy sample supersessions together through a reversible successor delta.",
            "Re-run the complete progressive gate against the exact successor; this focused EF evaluation is not SP acceptance.",
        ],
        "limits": [
            "This report evaluates proposed changes in memory; no manifest, shard, inventory, publication, or default changed.",
            "It covers the nine declared core EF component scopes only; area-level competencies remain separately identified in source context.",
            "The independent source verifier and deterministic sample checks are automated, not human pedagogical review.",
        ],
    }
    delta_path = OUT / "ef-progressive-census-delta-proposal-v4.json"
    gate_path = OUT / "ef-focused-in-memory-gate-report-v4.json"
    delta["focused_in_memory_gate_canonical_sha256"] = sha(canonical(focused_gate))
    delta_path.write_text(json.dumps(delta, ensure_ascii=False, indent=2) + "\n")
    gate_path.write_text(json.dumps(focused_gate, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({
        "status": delta["status"], "base": BASE_ID, "manifest_sha256": BASE_SHA,
        "eligible_records": len(all_current_ef), "code_definitions": sum(code_counts.values()),
        "component_competencies": sum(competency_counts.values()),
        "census_units": len(sample_provenance), "samples": len(proposed_samples),
        "superseded_legacy_samples": len(superseded_samples),
        "ef_scopes": [{"component": row["component"], "items": row["item_count"],
                       "ready": row["progressive_ready"], "issues": row["issues"],
                       "census_issues": row["census_issues"],
                       "missing_sample_sources": row["missing_sample_source_ids"]}
                      for row in target_scopes],
        "ef_scopes_ready_after_delta": sum(row["progressive_ready"] for row in target_scopes),
        "gate_report": str(gate_path.relative_to(ROOT)),
        "delta_proposal": str(delta_path.relative_to(ROOT)),
        "base_mutated": False,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
