#!/usr/bin/env python3
"""Add source-confirmed SE EI field names without marking inventory complete."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INDEX = "data/manifests/northeast.json"
INDEX_SHA256 = "837c1eecb2703b12eb00b9fb99cbe910cb60b9aa40c5cb67a78eb168a63a80f4"
HEADING_REPORT = "var/jobs/se-eief-component-heading-scan-20261106-r1/component-heading-report.json"
HEADING_REPORT_SHA256 = "74cf20edbdb2f39a08dea5c8802b51a8cdd3116742c7c96268929c6c1727e6f5"
FIELDS = [
    "O eu, o outro e o nós",
    "Corpo, gestos e movimentos",
    "Traços, sons, cores e formas",
    "Escuta, fala, pensamento e imaginação",
    "Espaços, tempos, quantidades, relações e transformações",
]
EF = ["Língua Portuguesa", "Arte", "Educação Física", "Língua Inglesa", "Matemática",
      "Ciências", "Geografia", "História", "Ensino Religioso"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(f"Expected exactly one {label} preimage, got {count}")
    return text.replace(old, new, 1)


def array(values: list[str], indent: str) -> str:
    return "[\n" + "\n".join(f'{indent}"{value}",' for value in values[:-1]) + f'\n{indent}"{values[-1]}"\n{indent[:-2]}]'


def main() -> dict:
    path = ROOT / INDEX
    raw = path.read_bytes()
    if sha(raw) != INDEX_SHA256:
        raise ValueError("source manifest preimage changed; refusing to edit")
    report_raw = (ROOT / HEADING_REPORT).read_bytes()
    if sha(report_raw) != HEADING_REPORT_SHA256:
        raise ValueError("heading report hash mismatch")
    report = json.loads(report_raw)
    if report["source"]["sha256"] != "974408a6d661c81aca12497be642d39f45aa8fa72b03e3ead7bc5fe19f1a033d" or any(
            not entry["present"] for entry in report["fields"].values()):
        raise ValueError("source heading proof is incomplete or mismatched")
    text = raw.decode("utf-8")
    start = text.index('  {\n    "id": "se-curriculo-ei-ef"')
    end = text.index('\n  },\n  {', start)
    prefix, source, suffix = text[:start], text[start:end], text[end:]
    parsed = json.loads(source + "\n  }")
    if parsed["stage_component_inventory"] != {"EI": [], "EF": EF}:
        raise ValueError("SE EI/EF stage inventory preimage changed")
    if parsed.get("inventory_complete") is not False or parsed.get("inventory_status") != "in_progress" or parsed.get("reconciliation_status") != "pending":
        raise ValueError("incomplete/reconciliation state preimage changed")

    source = replace_once(source, array(EF, "      "), array([*FIELDS, *EF], "      "), "top-level components")
    source = replace_once(source, '"components_observed": ' + array(EF, "        "),
                          '"components_observed": ' + array([*FIELDS, *EF], "        "), "observed components")
    source = replace_once(source, '"EI": [],', '"EI": ' + array(FIELDS, "        ") + ',', "EI stage inventory")
    method_old = '"method": "Leitura das páginas iniciais e identificação literal das entradas de sumário; conjunto ainda não reconciliado. Componentes não reconhecidos pela extração de texto permanecem pendentes.",'
    method_value = ("Inspeção automatizada de capa/sumário mais busca literal em todas as páginas físicas; cinco campos EI encontrados. "
                    f"Relatório: {HEADING_REPORT} (SHA-256 {HEADING_REPORT_SHA256}).")
    source = replace_once(source, method_old, '"method": ' + json.dumps(method_value, ensure_ascii=False) + ',', "inventory method")
    note_old = '"stage_component_inventory_note": "Apenas nomes literais já observados em sumário/figuras das páginas inspecionadas, separados por etapa. Inventário em andamento; lista não é afirmação de inexistência de outras partes."'
    note_value = ("Os cinco nomes EI listados foram encontrados literalmente na fonte; o inventário geral e a reconciliação de partes e unidades continuam pendentes. "
                  "Esta lista não afirma inexistência de outras partes.")
    source = replace_once(source, note_old, '"stage_component_inventory_note": ' + json.dumps(note_value, ensure_ascii=False), "inventory note")

    output = prefix + source + suffix
    after = json.loads(output)
    before_all = json.loads(raw)
    after_se = next(s for s in after if s.get("id") == "se-curriculo-ei-ef")
    before_se = next(s for s in before_all if s.get("id") == "se-curriculo-ei-ef")
    if after_se.get("components") != [*FIELDS, *EF] or after_se.get("stage_component_inventory") != {"EI": FIELDS, "EF": EF}:
        raise ValueError("updated component list failed read-back")
    for key in ("inventory_complete", "inventory_status", "reconciliation_status"):
        if after_se.get(key) != before_se.get(key):
            raise ValueError(f"unexpected status change for {key}")
    for before_source, after_source in zip(before_all, after):
        if before_source.get("id") != after_source.get("id"):
            raise ValueError("source order/identity changed")
        if before_source.get("id") != "se-curriculo-ei-ef" and before_source != after_source:
            raise ValueError(f"unrelated source changed: {before_source.get('id')}")
    path.write_text(output, encoding="utf-8")
    return {"path": INDEX, "preimage_sha256": sha(raw), "result_sha256": sha(path.read_bytes()),
            "source_id": "se-curriculo-ei-ef", "stage_component_inventory": {"EI": FIELDS, "EF": EF},
            "inventory_complete": after_se["inventory_complete"], "inventory_status": after_se["inventory_status"],
            "reconciliation_status": after_se["reconciliation_status"], "heading_report": HEADING_REPORT,
            "heading_report_sha256": HEADING_REPORT_SHA256, "unrelated_sources_changed": 0}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False))
