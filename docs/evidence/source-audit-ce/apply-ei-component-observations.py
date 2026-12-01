#!/usr/bin/env python3
"""Add source-confirmed CE EI field names without marking inventory complete."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
INDEX = "data/manifests/northeast.json"
INDEX_SHA256 = "d48aca15a74302da0b108125794754cbd76490735a3d415a7df0eaeb20bb54a8"
HEADING_REPORT = "var/jobs/ce-eief-component-heading-scan-20261106-r1/component-heading-report.json"
HEADING_REPORT_SHA256 = "f915287ce8e0f78d3b45e031094bd29486210d5bc54666bf8bb3845d940ac7ee"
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


def main() -> dict:
    index_path = ROOT / INDEX
    raw = index_path.read_bytes()
    if sha(raw) != INDEX_SHA256:
        raise ValueError("source manifest preimage changed; refusing to edit")
    report_path = ROOT / HEADING_REPORT
    report_raw = report_path.read_bytes()
    if sha(report_raw) != HEADING_REPORT_SHA256:
        raise ValueError("heading report hash mismatch")
    report = json.loads(report_raw)
    if report["source"]["sha256"] != "0bebb123f293c102f1ce8e2da837ad1f9b238232314a60e2ee2bfab856356d19":
        raise ValueError("source identity mismatch")
    if any(not entry["present"] for entry in report["fields"].values()):
        raise ValueError("not all five EI field headings found")
    text = raw.decode("utf-8")
    start = text.index('  {\n    "id": "ce-dcrc-ei-ef-2019"')
    end = text.index('\n  },\n  {', start)
    prefix, source, suffix = text[:start], text[start:end], text[end:]
    parsed = json.loads(source + "\n  }")
    if parsed["stage_component_inventory"] != {"EI": [FIELDS[0], FIELDS[3]], "EF": EF}:
        raise ValueError("CE EI/EF stage inventory preimage changed")
    if parsed.get("inventory_complete") is not False or parsed.get("inventory_status") != "in_progress" or parsed.get("reconciliation_status") != "pending":
        raise ValueError("incomplete/reconciliation state preimage changed")

    def array(values: list[str], indent: str = "      ") -> str:
        return "[\n" + "\n".join(f'{indent}"{value}",' for value in values[:-1]) + f'\n{indent}"{values[-1]}"\n{indent[:-2]}]'

    old_components = array([FIELDS[0], FIELDS[3], *EF])
    new_components = array([*FIELDS, *EF])
    source = replace_once(source, old_components, new_components, "top-level components")
    old_observed = array([FIELDS[0], FIELDS[3], *EF], indent="        ")
    new_observed = array([*FIELDS, *EF], indent="        ")
    source = replace_once(source, old_observed, new_observed, "observed components")
    old_ei = array([FIELDS[0], FIELDS[3]], indent="        ")
    new_ei = array(FIELDS, indent="        ")
    source = replace_once(source, old_ei, new_ei, "EI stage inventory")

    method_old = '"method": "Leitura das páginas iniciais e identificação literal das entradas de sumário; conjunto ainda não reconciliado. Componentes não reconhecidos pela extração de texto permanecem pendentes.",'
    method_value = ("Inspeção automatizada de capa/sumário mais busca literal em todas as páginas físicas; cinco campos EI encontrados. "
                    f"Relatório: {HEADING_REPORT} (SHA-256 {HEADING_REPORT_SHA256}).")
    method_new = '"method": ' + json.dumps(method_value, ensure_ascii=False) + ','
    source = replace_once(source, method_old, method_new, "inventory method")
    note_old = '"stage_component_inventory_note": "Apenas nomes literais já observados em sumário/figuras das páginas inspecionadas, separados por etapa. Inventário em andamento; lista não é afirmação de inexistência de outras partes."'
    note_value = ("Os cinco nomes EI listados foram encontrados literalmente na fonte; o inventário geral e a reconciliação de partes e unidades continuam pendentes. "
                  "Esta lista não afirma inexistência de outras partes.")
    note_new = '"stage_component_inventory_note": ' + json.dumps(note_value, ensure_ascii=False)
    source = replace_once(source, note_old, note_new, "inventory note")

    output = prefix + source + suffix
    after = json.loads(output)
    before_all = json.loads(raw)
    before_ce = next(s for s in before_all if s.get("id") == "ce-dcrc-ei-ef-2019")
    after_ce = next(s for s in after if s.get("id") == "ce-dcrc-ei-ef-2019")
    expected = {"EI": FIELDS, "EF": EF}
    if after_ce.get("components") != [*FIELDS, *EF] or after_ce.get("stage_component_inventory") != expected:
        raise ValueError("updated component list failed read-back")
    for key in ("inventory_complete", "inventory_status", "reconciliation_status"):
        if after_ce.get(key) != before_ce.get(key):
            raise ValueError(f"unexpected state change for {key}")
    for before_source, after_source in zip(before_all, after):
        if before_source.get("id") != after_source.get("id"):
            raise ValueError("source order/identity changed")
        if before_source.get("id") != "ce-dcrc-ei-ef-2019" and before_source != after_source:
            raise ValueError(f"unrelated source changed: {before_source.get('id')}")
    index_path.write_text(output, encoding="utf-8")
    new_bytes = index_path.read_bytes()
    return {"path": INDEX, "preimage_sha256": sha(raw), "result_sha256": sha(new_bytes),
            "source_id": "ce-dcrc-ei-ef-2019", "stage_component_inventory": expected,
            "inventory_complete": after_ce["inventory_complete"],
            "inventory_status": after_ce["inventory_status"],
            "reconciliation_status": after_ce["reconciliation_status"],
            "heading_report": HEADING_REPORT, "heading_report_sha256": HEADING_REPORT_SHA256,
            "unrelated_sources_changed": 0}


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False))
