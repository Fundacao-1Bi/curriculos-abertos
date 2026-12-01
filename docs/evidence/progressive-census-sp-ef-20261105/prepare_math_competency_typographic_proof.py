#!/usr/bin/env python3
"""Pin an independently reviewed, one-span Math competency normalization proposal."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "typographic-math-competency"
BASE_PATH = ROOT / "data/bundles/common-base-20261105/snapshot.manifest.json"
BASE_ID = "ca-ded979edfd000badc9ec"
BASE_SHA = "03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55"
SOURCE_ID = "sp-curriculo-eief-isbn"
SOURCE_SHA = "f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500"
ITEM_ID = "ca:sp-curriculo-eief-isbn:section:matematica:number:1"
ITEM_TEXT = "tecno- lógicos"
CORRECTED = "tecnológicos"
PDF_PATH = ROOT / "data/raw/SP/sp-curriculo-eief-isbn.pdf"
SIDE_PATH = ROOT / "data/manifests/uncoded/sp-eief-structured-v4-items.json"
LISTS_PATH = ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/primary-census-lists.json"
VISUAL_PATH = OUT / "page-222-competency-1-crop.png"

sha = lambda value: hashlib.sha256(value).hexdigest()
canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")


def write_canonical(name, value):
    path = OUT / name
    with path.open("xb") as stream:
        stream.write(canonical(value))
    return path.read_bytes()


def main():
    outputs = ["candidate.json", "review-adapted.json", "sample.json",
               "component-census.json", "visual-review.json", "verification.json"]
    OUT.mkdir(exist_ok=True)
    if any((OUT / name).exists() for name in outputs) or VISUAL_PATH.exists():
        raise SystemExit(f"proof outputs already exist in {OUT}")

    base_bytes = BASE_PATH.read_bytes()
    if sha(base_bytes) != BASE_SHA:
        raise SystemExit("common-base manifest changed")
    source_bytes = PDF_PATH.read_bytes()
    if sha(source_bytes) != SOURCE_SHA:
        raise SystemExit("SP EIEF primary PDF changed")
    sys.path.insert(0, str(ROOT / "pipeline"))
    from release_check import read_checker_publication
    from typographic_span_proof import verify_typographic_span_package

    bundle = read_checker_publication(ROOT, BASE_PATH)
    item = next(row for row in bundle["items"] if row.get("id") == ITEM_ID)
    source = next(row for row in bundle["sources"] if row.get("id") == SOURCE_ID)
    side_bytes = SIDE_PATH.read_bytes()
    sidecar = json.loads(side_bytes)
    source_record = next(row for row in sidecar["items"]
                         if f"ca:{SOURCE_ID}:section:{row.get('key')}" == ITEM_ID)
    lists = json.loads(LISTS_PATH.read_text(encoding="utf-8"))
    competency_list = next(row for row in lists["competency_lists"]
                           if row.get("heading_page") == 222)
    positions = [position for position in item.get("positions", [])
                 if position.get("stage") == "EF" and position.get("component") == "Matemática"]
    if (source.get("sha256") != SOURCE_SHA or item.get("code") is not None
            or len(positions) != 1 or positions[0].get("years") is not None
            or positions[0].get("position_origin") != "explicit_original_competency_list_heading"
            or source_record.get("text") != item.get("text")
            or source_record.get("code") is not None or competency_list.get("items") != 8
            or competency_list.get("pages") != [222]):
        raise SystemExit("current item, source sidecar, position, or independent list preimage changed")
    occurrences = list(re.finditer(re.escape(ITEM_TEXT), item["text"]))
    if len(occurrences) != 1:
        raise SystemExit("expected one unique tecno- lógicos span")
    occurrence = occurrences[0]
    proposed_text = item["text"][:occurrence.start()] + CORRECTED + item["text"][occurrence.end():]

    body = next(evidence for evidence in item["evidence"]
                if evidence.get("source_id") == SOURCE_ID
                and evidence.get("page") == 222
                and evidence.get("evidence_role") != "code_locator")
    with pymupdf.open(stream=source_bytes, filetype="pdf") as pdf:
        page = pdf[221]
        bbox = pymupdf.Rect(body["bbox"])
        clip_text = page.get_text("text", clip=bbox)
        boundaries = list(re.finditer(r"tecno-[ \t]*\n[ \t]*lógicos", clip_text, re.IGNORECASE))
        if len(boundaries) != 1:
            raise SystemExit("primary PDF does not reproduce a unique physical end-of-line hyphen")
        match = boundaries[0]
        crop = page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=bbox,
                               colorspace=pymupdf.csRGB, alpha=False, annots=False)
        crop.save(VISUAL_PATH)
        rendered_sha = sha(crop.samples)
        clip_sha = sha(clip_text.encode("utf-8"))

    visual_review = {
        "schema": "sp-eief-independent-line-wrap-review/1",
        "reviewer": "agent:eief_census_delta",
        "reviewer_type": "automated",
        "reviewed_on": "2026-11-05",
        "source_id": SOURCE_ID, "artifact_sha256": SOURCE_SHA,
        "item_id": ITEM_ID, "page": 222,
        "page_image_path": str(VISUAL_PATH.relative_to(ROOT)),
        "page_image_sha256": sha(VISUAL_PATH.read_bytes()),
        "body_bbox": body["bbox"],
        "clip_text_sha256": clip_sha,
        "render_samples_sha256": rendered_sha,
        "printed_boundary": match.group(),
        "observed_sequence": "tecno- / lógicos",
        "verdict": "line_end_hyphen_continues_the_same_word",
        "proposed_join": CORRECTED,
        "semantic_decision": "The physical hyphen ends the printed line; the immediate continuation completes the Portuguese word tecnológicos.",
        "reviewer_message_sha256": None,
        "limit": "This is a lexical review only; it does not attest curricular position or pedagogy.",
    }
    visual_bytes = write_canonical("visual-review.json", visual_review)

    prior_sample = {
        "item_id": ITEM_ID, "source_id": SOURCE_ID, "uf": "SP", "stage": "EF",
        "component": "Matemática", "code": None, "page": 222,
        "artifact_sha256": SOURCE_SHA, "year_stratum": None,
        "text_sha256": sha(item["text"].encode("utf-8")),
        "evidence": item["evidence"], "position": positions,
        "method": "proposed-un-coded-competency-sample/1",
    }
    sample_bytes = write_canonical("sample.json", {
        "kind": "progressive-sample-sidecar-not-publication",
        "source_id": SOURCE_ID, "artifact_sha256": SOURCE_SHA,
        "publication": BASE_ID, "manifest_sha256": BASE_SHA,
        "samples": [prior_sample],
    })
    census_wrapper = {
        "summary": {"source_id": SOURCE_ID, "source_sha256": SOURCE_SHA},
        "primary_census_path": str((ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json").relative_to(ROOT)),
        "primary_census_sha256": sha((ROOT / "docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json").read_bytes()),
        "lists_path": str(LISTS_PATH.relative_to(ROOT)),
        "lists_sha256": sha(LISTS_PATH.read_bytes()),
        "competency_lists": [{"component": "Matemática", "heading_page": 222,
                              "heading": "Competências Específicas de Matemática para o Ensino Fundamental",
                              "pages": [222], "items": 8}],
    }
    census_bytes = write_canonical("component-census.json", census_wrapper)

    change = {
        "start": occurrence.start(), "end": occurrence.end(),
        "printed_flattened": ITEM_TEXT, "replacement": CORRECTED, "decision": "join",
        "decision_actor_id": "agent:sp-ef-typographic-proposal",
        "primary_evidence": [{
            "source_id": SOURCE_ID, "page": 222, "bbox": body["bbox"],
            "clip_text_sha256": clip_sha,
            "literal_physical_boundary": match.group(), "boundary_ordinal": 0,
        }],
    }
    candidate = {
        "source_id": SOURCE_ID, "kind": "isolated-proposal-not-integrated",
        "source_sha256": SOURCE_SHA, "base_manifest_sha256": BASE_SHA,
        "sample_sidecar_sha256": sha(sample_bytes), "input_sidecar_sha256": sha(side_bytes),
        "items": [{"item_id": ITEM_ID, "source_id": SOURCE_ID, "code": None,
                   "before_text": item["text"],
                   "before_text_sha256": sha(item["text"].encode("utf-8")),
                   "proposed_text": proposed_text,
                   "proposed_text_sha256": sha(proposed_text.encode("utf-8")),
                   "position_change": False, "code_change": False, "changes": [change]}],
        "independent_visual_review_path": str((OUT / "visual-review.json").relative_to(ROOT)),
        "independent_visual_review_sha256": sha(visual_bytes),
    }
    candidate_bytes = write_canonical("candidate.json", candidate)
    review = {
        "source_sha256": SOURCE_SHA, "candidate_sha256": sha(candidate_bytes),
        "actor_id": "agent:eief_census_delta", "actor_type": "automated",
        "result": "pass_with_limits", "samples": 1, "decisions": 1,
        "items": [{"item_id": ITEM_ID, "code": None,
                   "before_text_sha256": sha(item["text"].encode("utf-8")),
                   "proposed_text_sha256": sha(proposed_text.encode("utf-8")),
                   "joins": [{"stored": ITEM_TEXT, "adjudicated_word": CORRECTED,
                              "start": occurrence.start(), "end": occurrence.end(),
                              "source_line_boundary_confirmed": True,
                              "semantic_decision": visual_review["semantic_decision"]}],
                   "non_target_text_unchanged": True,
                   "code_and_position_change_not_requested": True,
                   "page": 222, "bbox": body["bbox"],
                   "clip_text_sha256": clip_sha, "render_samples_sha256": rendered_sha,
                   "visual_review_path": str((OUT / "visual-review.json").relative_to(ROOT)),
                   "visual_review_sha256": sha(visual_bytes)}],
    }
    review_bytes = write_canonical("review-adapted.json", review)

    evidence = {
        "candidate": {"path": str((OUT / "candidate.json").relative_to(ROOT)), "sha256": sha(candidate_bytes)},
        "review": {"path": str((OUT / "review-adapted.json").relative_to(ROOT)), "sha256": sha(review_bytes)},
        "sample": {"path": str((OUT / "sample.json").relative_to(ROOT)), "sha256": sha(sample_bytes)},
        "source_sidecar": {"path": str(SIDE_PATH.relative_to(ROOT)), "sha256": sha(side_bytes)},
        "component_census": {"path": str((OUT / "component-census.json").relative_to(ROOT)), "sha256": sha(census_bytes)},
    }
    pins = {name: data for name, data in zip(
        ("candidate", "review", "sample", "source_sidecar", "pdf"),
        (candidate_bytes, review_bytes, sample_bytes, side_bytes, source_bytes))}
    verified = verify_typographic_span_package(
        candidate_bytes=candidate_bytes, review_bytes=review_bytes, sample_bytes=sample_bytes,
        source_sidecar_bytes=side_bytes, pdf_bytes=source_bytes,
        expected_hashes={name: sha(data) for name, data in pins.items()},
    )
    with (OUT / "verification.json").open("x", encoding="utf-8") as stream:
        json.dump({"status": "verified_proposed_uninstalled", "verified": verified,
                   "candidate_sha256": sha(candidate_bytes), "review_sha256": sha(review_bytes),
                   "sample_sha256": sha(sample_bytes), "source_sidecar_sha256": sha(side_bytes),
                   "component_census_sha256": sha(census_bytes), "source_sha256": SOURCE_SHA,
                   "base_manifest_sha256": BASE_SHA, "sample_proof": evidence,
                   "limits": ["The proof validates one text join only; it does not install content, attest position, or approve a publication.",
                              "Position for this no-code competency is established by the separate EF census and source list heading."]},
                  stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"status": "verified_proposed_uninstalled", "item_id": ITEM_ID,
                      "before_text_sha256": sha(item["text"].encode("utf-8")),
                      "proposed_text": proposed_text,
                      "proposed_text_sha256": sha(proposed_text.encode("utf-8")),
                      "verified_spans": verified["verified_spans"],
                      "visual_review_sha256": sha(visual_bytes),
                      "verification": str((OUT / "verification.json").relative_to(ROOT)),
                      "base_mutated": False}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
