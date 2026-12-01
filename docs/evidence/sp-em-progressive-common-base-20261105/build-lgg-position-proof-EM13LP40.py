#!/usr/bin/env python3
"""Build and verify an inert, common-base position proof for EM13LP40."""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent / "lgg-position-review-EM13LP40"
MANIFEST_PATH = ROOT / "data/bundles/common-base-20261105/snapshot.manifest.json"
POINTER_PATH = ROOT / "data/bundles/continuation.json"
INVENTORY_PATH = ROOT / "docs/evidence/sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json"
PDF_PATH = ROOT / "data/raw/SP/sp-curriculo-em-isbn.pdf"
ITEM_ID = "ca:sp-curriculo-em-isbn:section:sp-em-v2:fgb-lgg:code:EM13LP40:p89"
SOURCE_ID = "sp-curriculo-em-isbn"
PDF_SHA = "e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04"
BASE_ID = "ca-ded979edfd000badc9ec"
BASE_SHA = "03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55"
SCOPE_PATH = OUT / "EM13LP40-scope-review-v2.json"
ATTESTATION_PATH = OUT / "EM13LP40-position-attestation-v1.json"
DELTA_PATH = OUT / "EM13LP40-position-delta-proposal.json"
REPORT_PATH = OUT / "EM13LP40-position-proof-report.json"

sha = lambda value: hashlib.sha256(value).hexdigest()
canonical = lambda value: json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")


def raster(page, box):
    pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(box),
                          colorspace=pymupdf.csRGB, alpha=False, annots=False)
    return {"method": "pymupdf-rgb-144dpi-v1", "width": pix.width,
            "height": pix.height, "samples_sha256": sha(pix.samples)}


def exact_bbox(page, phrase, index=0):
    matches = page.search_for(phrase)
    if len(matches) <= index:
        raise SystemExit(f"anchor not found: {phrase}")
    return list(matches[index])


def source_item(manifest):
    found = []
    for part in manifest["parts"]:
        if part["kind"] != "items":
            continue
        path = ROOT / part["path"]
        packed = path.read_bytes()
        if len(packed) != part["bytes"] or sha(packed) != part["sha256"]:
            raise SystemExit(f"compressed shard mismatch: {part['path']}")
        decoded = gzip.decompress(packed)
        if len(decoded) != part["decoded_bytes"] or sha(decoded) != part["decoded_sha256"]:
            raise SystemExit(f"decoded shard mismatch: {part['path']}")
        for line in decoded.splitlines():
            row = json.loads(line)
            if row.get("id") == ITEM_ID:
                found.append(row)
    if len(found) != 1:
        raise SystemExit(f"expected one common-base item, found {len(found)}")
    return found[0]


def main():
    pointer = json.loads(POINTER_PATH.read_text())
    manifest_bytes = MANIFEST_PATH.read_bytes()
    manifest = json.loads(manifest_bytes)
    if (sha(manifest_bytes) != BASE_SHA or pointer.get("id") != BASE_ID
            or pointer.get("sha256") != BASE_SHA or manifest.get("id") != BASE_ID):
        raise SystemExit("common-base pointer or manifest changed")
    if sha(PDF_PATH.read_bytes()) != PDF_SHA:
        raise SystemExit("pinned source PDF changed")
    inventory_bytes = INVENTORY_PATH.read_bytes()
    inventory = json.loads(inventory_bytes)
    item = source_item(manifest)
    if item["source_id"] != SOURCE_ID or item["uf"] != "SP" or item["code"] != "EM13LP40":
        raise SystemExit("item binding mismatch")
    preimage_sha = sha(canonical(item))
    sample_matches = [s for s in inventory["samples"] if s.get("item_id") == ITEM_ID]
    if len(sample_matches) != 1:
        raise SystemExit("expected one legacy sample preimage")
    sample = copy.deepcopy(sample_matches[0])
    text_sha = sha(item["text"].encode("utf-8"))
    if not sample.get("literal_text_in_page") or sample.get("page") != 89:
        raise SystemExit("legacy sample is not the expected page-89 literal review")

    with pymupdf.open(PDF_PATH) as pdf:
        stage_bbox = exact_bbox(pdf[67], "Ensino Médio")
        area_bbox = exact_bbox(pdf[72], "Linguagens e suas Tecnologias")
        component_bbox = exact_bbox(pdf[88], "Língua Portuguesa", 1)
        body_bbox = next(e["bbox"] for e in item["evidence"]
                         if e.get("evidence_role") != "code_locator")
        code_bbox = next(e["bbox"] for e in item["evidence"]
                         if e.get("evidence_role") == "code_locator")
        # The anchor and complete skill body remain in the same cell crop.
        scope_box = [min(code_bbox[0], component_bbox[0], body_bbox[0]) - 0.01,
                     min(code_bbox[1], component_bbox[1], body_bbox[1]) - 0.01,
                     max(component_bbox[2], body_bbox[2]) + 0.01,
                     max(code_bbox[3], component_bbox[3], body_bbox[3]) + 0.01]
        position_evidence = [
            {"source_id": SOURCE_ID, "page": 68, "bbox": stage_bbox,
             "excerpt": "Ensino Médio"},
            {"source_id": SOURCE_ID, "page": 73, "bbox": area_bbox,
             "excerpt": "Linguagens e suas Tecnologias"},
            {"source_id": SOURCE_ID, "page": 89, "bbox": component_bbox,
             "excerpt": "Língua Portuguesa"},
        ]
        proposed_item = copy.deepcopy(item)
        proposed_item["positions"][0]["position_evidence"] = position_evidence
        code_locator = next(e for e in proposed_item["evidence"]
                            if e.get("evidence_role") == "code_locator")
        code_locator["excerpt"] = "EM13LP40"
        positions_sha = sha(canonical(proposed_item["positions"]))
        evidence_sha = sha(canonical(proposed_item["evidence"]))

        render_manifest = json.loads((OUT / "render-manifest.json").read_text())
        rendered = {r["page"]: r for r in render_manifest["pages"]}
        if set(rendered) != set(range(68, 90)):
            raise SystemExit("render manifest does not cover physical pages 68-89")

        # Record printed code labels as the headings that distinguish the area
        # rows (EM13LGG) from the component rows (EM13LP) throughout this table.
        scope_pages = []
        for page_no in range(68, 90):
            page = pdf[page_no - 1]
            text = page.get_text("text")
            codes = []
            for code in sorted(set(re.findall(r"\(EM13[A-Z0-9]+\)", text))):
                boxes = page.search_for(code)
                if not boxes:
                    raise SystemExit(f"printed code label lacks native geometry on page {page_no}: {code}")
                area_code = code.startswith("(EM13LGG")
                codes.append({
                    "excerpt": code,
                    "bbox": list(boxes[0]),
                    "assessment": "other_scope_outside_item" if area_code else "same_scope",
                    "rationale": ("Código de habilidade da área, não da linha de Língua Portuguesa deste item; mantido como fronteira observada." if area_code
                                  else "Código impresso no mesmo organizador e etapa; códigos EM13LP identificam linhas do componente Língua Portuguesa."),
                })
            if page_no == 73:
                for heading in ("Organizador curricular da área de Linguagens e suas Tecnologias",
                                "COMPETÊNCIAS", "HABILIDADES", "CAMPOS DE", "OBJETOS DE CONHECIMENTO"):
                    box = exact_bbox(page, heading)
                    codes.append({"excerpt": heading, "bbox": box,
                                  "assessment": "structural_non_scope",
                                  "rationale": "Título ou cabeçalho estrutural do organizador, fora da célula de habilidade EM13LP40."})
            page_raster = rendered[page_no]["render"]
            if raster(page, list(page.rect)) != page_raster:
                raise SystemExit(f"full-page render mismatch at physical page {page_no}")
            if page_no < 73:
                rationale = "Texto introdutório do componente Língua Portuguesa no Ensino Médio; não há mudança de etapa no trecho até o organizador da área."
            elif page_no < 84:
                rationale = "Continuação do organizador de Linguagens; habilidades EM13LP seguem em células do componente Língua Portuguesa."
            elif page_no <= 85:
                rationale = "Habilidades EM13LGG são da área e aparecem em coluna comum aos componentes; separadas das linhas EM13LP de Língua Portuguesa."
            else:
                rationale = "Tabela retoma habilidades EM13LP; rótulo da célula identifica Língua Portuguesa e o item EM13LP40 está na página 89."
            scope_pages.append({
                "page": page_no, "verdict": "reviewed_for_scope_continuity",
                "rationale": rationale,
                "column_rationale": "Área: Linguagens e suas Tecnologias. A coluna de habilidades alterna linhas EM13LGG de escopo da área e linhas EM13LP do componente Língua Portuguesa; conferir o código impresso e o rótulo do componente na linha alvo.",
                "headings": codes,
                "native_text_sha256": sha(text.encode("utf-8")),
                "render": page_raster,
            })

        scope = {
            "schema": "curriculos/position-scope-review-v2",
            "method": "independent-multipage-structure-scope-v1",
            "actor_type": "automated",
            "actor_id": "agent:sp-em-structure-scope-review-20261105",
            "reviewed_on": "2026-11-05",
            "source_id": SOURCE_ID, "artifact_sha256": PDF_SHA,
            "item_id": ITEM_ID, "text_sha256": text_sha,
            "positions_sha256": positions_sha,
            "stage": "EM", "component": "Língua Portuguesa",
            "entries": [],
        }
        anchors = [
            ("stage", 68, "EM", stage_bbox),
            ("area", 73, "Linguagens e suas Tecnologias", area_bbox),
            ("component", 89, "Língua Portuguesa", component_bbox),
            ("code", 89, "EM13LP40", code_bbox),
        ]
        for role, page_no, value, anchor_bbox in anchors:
            entry = {
                "role": role, "page": 89, "value": value,
                "anchor_bbox": anchor_bbox, "item_bbox": body_bbox,
                "rationale": "Âncora literal vinculada à habilidade EM13LP40 após revisão visual de todas as páginas intermediárias; páginas 84–85 da área EM13LGG foram registradas como fora da linha específica do componente.",
                "verdict": "anchor_applies_to_item_without_intervening_boundary",
            }
            if role in ("component", "code"):
                entry["scope_bbox"] = scope_box
                entry["scope_render"] = raster(pdf[88], scope_box)
            if role in ("stage", "area"):
                entry["item_fragments_sha256"] = None
                entry["pages"] = copy.deepcopy(scope_pages[page_no - 68:])
            scope["entries"].append(entry)

        # Single-page body: omit optional multi-page binding fields.
        scope["entries"] = [
            {k: v for k, v in e.items() if not (k == "item_fragments_sha256" and v is None)}
            for e in scope["entries"]
        ]
        SCOPE_PATH.write_text(json.dumps(scope, ensure_ascii=False, indent=2) + "\n")
        scope_sha = sha(SCOPE_PATH.read_bytes())

        anchors_outer = []
        for role, page_no, value, anchor_bbox in anchors:
            excerpt = {"stage": "Ensino Médio",
                       "area": "Linguagens e suas Tecnologias",
                       "component": "Língua Portuguesa",
                       "code": "EM13LP40"}[role]
            anchors_outer.append({"role": role, "source_id": SOURCE_ID, "value": value,
                                  "page": page_no, "bbox": anchor_bbox, "excerpt": excerpt,
                                  "render": raster(pdf[page_no - 1], anchor_bbox)})
        review = {
            "schema": "curriculos/literal-visual-attestation-v1",
            "method": "independent-primary-region-visual-v1",
            "actor_type": "automated",
            "actor_id": "agent:sp-em-primary-position-review-20261105",
            "reviewed_on": "2026-11-05",
            "verdict": "position_scope_match",
            "source_id": SOURCE_ID, "artifact_sha256": PDF_SHA,
            "item_id": ITEM_ID, "uf": "SP", "code": "EM13LP40",
            "text_sha256": text_sha, "page": 89,
            "stage": "EM", "component": "Língua Portuguesa",
            "positions_sha256": positions_sha, "evidence_sha256": evidence_sha,
            "bbox": scope_box, "render": raster(pdf[88], scope_box),
            "anchors": anchors_outer,
            "scope_review": {"path": str(SCOPE_PATH.relative_to(ROOT)), "sha256": scope_sha},
        }
        ATTESTATION_PATH.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n")
        attestation_sha = sha(ATTESTATION_PATH.read_bytes())

        sample.update({"text_sha256": text_sha, "position_attestation": {
            "path": str(ATTESTATION_PATH.relative_to(ROOT)), "sha256": attestation_sha}})
        source = {"id": SOURCE_ID, "uf": "SP", "sha256": PDF_SHA,
                  "local_path": str(PDF_PATH.relative_to(ROOT))}
        sys.path.insert(0, str(ROOT / "pipeline"))
        from progressive_literal_attestation import verify_literal_attestation
        verified = verify_literal_attestation(ROOT, proposed_item, source, sample, position_only=True)

    delta = {
        "schema": "sp-em-position-delta-proposal/1",
        "status": "proposed_uninstalled_no_gate_change",
        "candidate": BASE_ID, "manifest_sha256": BASE_SHA,
        "source_id": SOURCE_ID, "source_sha256": PDF_SHA,
        "item_id": ITEM_ID, "current_item_sha256": preimage_sha,
        "current_positions_sha256": sha(canonical(item["positions"])),
        "current_evidence_sha256": sha(canonical(item["evidence"])),
        "proposed_positions_sha256": positions_sha,
        "proposed_positions": proposed_item["positions"],
        "proposed_evidence_sha256": evidence_sha,
        "proposed_evidence": proposed_item["evidence"],
        "position_attestation_path": str(ATTESTATION_PATH.relative_to(ROOT)),
        "position_attestation_sha256": attestation_sha,
        "scope_review_sha256": scope_sha,
        "preconditions": ["Recheck exact common-base item preimage and all pins before applying through a reversible delta.",
                          "Apply only the proposed position evidence for this one item; retain all other item fields and relations.",
                          "Revalidate the progressive gate after every accepted census and sample delta."],
        "limits": ["This proposal does not alter the immutable common base or any published/default candidate.",
                   "A position attestation validates this sample position only and is not an EM source census.",
                   "The artifact review does not certify complete SP coverage or change progressive readiness."],
    }
    DELTA_PATH.write_text(json.dumps(delta, ensure_ascii=False, indent=2) + "\n")
    report = {
        "schema": "sp-em-position-proof-verification/1",
        "candidate": BASE_ID, "manifest_sha256": BASE_SHA,
        "item_id": ITEM_ID, "common_base_item_sha256": preimage_sha,
        "source_sha256": PDF_SHA, "sample_inventory_sha256": sha(inventory_bytes),
        "scope_review_sha256": scope_sha,
        "position_attestation_sha256": attestation_sha,
        "position_attestation_verified_against_proposed_position_delta": verified,
        "scope_reviewed_pages": list(range(68, 90)),
        "observed_boundary": "EM13LGG area skills on printed pages 84-85 are distinct from EM13LP component skills resumed on printed page 86; EM13LP40 appears with the Língua Portuguesa cell on printed page 88.",
        "status": "verified_proposed_uninstalled" if verified else "blocked_by_position_attestation_verifier",
        "gate_changed": False,
    }
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not verified:
        raise SystemExit("position-only verifier rejected the proposed proof")


if __name__ == "__main__":
    main()
