#!/usr/bin/env python3
"""Record PA EM's four source-confirmed FGB areas as provisional inventory."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INDEX = "data/manifests/north.json"
INDEX_SHA256 = "c38ebccda01753cc8b548b2c2a560962b012891f9a005d7d39332371bf6f8493"
REPORT = "var/jobs/pa-em-area-heading-scan-20261106-r1/area-heading-report.json"
REPORT_SHA256 = "2aafc4876cda3199b359574b07cdedca4a076a301982ea14f5de446defeeb4b8"
AREAS = ["Linguagens e suas Tecnologias", "Matemática e suas Tecnologias",
         "Ciências da Natureza e suas Tecnologias", "Ciências Humanas e Sociais Aplicadas"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    if text.count(old) != 1:
        raise ValueError(f"Expected exactly one {label} preimage, got {text.count(old)}")
    return text.replace(old, new, 1)


def property_value(key: str, value) -> str:
    lines = json.dumps(value, ensure_ascii=False, indent=2).splitlines()
    return f'"{key}": ' + lines[0] + "\n" + "\n".join("    " + line for line in lines[1:])


def main() -> dict:
    path = ROOT / INDEX
    raw = path.read_bytes()
    if sha(raw) != INDEX_SHA256:
        raise ValueError("source manifest preimage changed; refusing to edit")
    report_raw = (ROOT / REPORT).read_bytes()
    if sha(report_raw) != REPORT_SHA256:
        raise ValueError("area heading report hash mismatch")
    report = json.loads(report_raw)
    if report["source"]["sha256"] != "bff37d64789c84cc94b50b55a559fcf84b21b02c30ea38766588b5dba68f316e":
        raise ValueError("source identity mismatch")
    if any(not entry["present"] for entry in report["areas"].values()):
        raise ValueError("not all four FGB headings were found")
    text = raw.decode("utf-8")
    start = text.index('  {\n    "id": "pa-dcepa-em"')
    end = text.index('\n  },\n  {', start)
    prefix, source, suffix = text[:start], text[start:end], text[end:]
    parsed = json.loads(source + "\n  }")
    if parsed.get("components") != [] or any(key in parsed for key in ("stage_component_inventory", "inventory_complete", "inventory_status", "inventory_evidence")) or parsed.get("reconciliation_status") != "pending":
        raise ValueError("PA EM inventory preimage changed")

    evidence = {
        "type": "automated_source_heading_scan",
        "actor_type": "automated",
        "actor_id": "codex:source-audit-pa:pa-em-area-heading-scan",
        "method": f"pypdf native text scan of all 646 physical pages; four literal FGB area headings found. Report: {REPORT} (SHA-256 {REPORT_SHA256}).",
        "components_observed": AREAS,
        "status": "in_progress",
        "stage_component_inventory_note": "Os quatro nomes de área foram encontrados literalmente na fonte. O inventário completo de aprendizagem e a disposição de itinerários EMIF, registros EM13LP e partes normativas continuam pendentes; esta lista é provisória.",
    }
    inventory_properties = [
        property_value("components", AREAS),
        property_value("stage_component_inventory", {"EM": AREAS}),
        '"inventory_complete": false',
        '"inventory_status": "in_progress"',
        property_value("inventory_evidence", evidence),
    ]
    source = replace_once(source, '"components": [],', ',\n    '.join(inventory_properties) + ',', "components/inventory properties")
    output = prefix + source + suffix
    after = json.loads(output)
    before_all = json.loads(raw)
    after_pa = next(s for s in after if s.get("id") == "pa-dcepa-em")
    before_pa = next(s for s in before_all if s.get("id") == "pa-dcepa-em")
    if after_pa.get("components") != AREAS or after_pa.get("stage_component_inventory") != {"EM": AREAS}:
        raise ValueError("PA EM area list failed read-back")
    if after_pa.get("inventory_complete") is not False or after_pa.get("inventory_status") != "in_progress" or after_pa.get("reconciliation_status") != "pending":
        raise ValueError("PA EM pending state was not preserved")
    for before_source, after_source in zip(before_all, after):
        if before_source.get("id") != after_source.get("id"):
            raise ValueError("source order/identity changed")
        if before_source.get("id") != "pa-dcepa-em" and before_source != after_source:
            raise ValueError(f"unrelated source changed: {before_source.get('id')}")
    path.write_text(output, encoding="utf-8")
    return {"path": INDEX, "preimage_sha256": sha(raw), "result_sha256": sha(path.read_bytes()),
            "source_id": "pa-dcepa-em", "stage_component_inventory": {"EM": AREAS},
            "inventory_complete": after_pa["inventory_complete"], "inventory_status": after_pa["inventory_status"],
            "reconciliation_status": after_pa["reconciliation_status"], "report": REPORT,
            "report_sha256": REPORT_SHA256, "unrelated_sources_changed": 0}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False))
