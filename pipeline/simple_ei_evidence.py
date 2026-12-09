"""Restore verified documentary anchors for migrated Educação Infantil records."""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

ANCHOR_FIELDS = frozenset({
    "page", "excerpt", "bbox", "section", "locator", "printed_page",
    "method", "coordinate_space", "evidence_role",
})
AGE_INTERVAL_FIELDS = frozenset({
    "age_min_months", "age_max_months", "age_interval_origin", "age_evidence",
})
SHA256 = re.compile(r"[a-f0-9]{64}")


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Campo JSON repetido: {key!r}")
        result[key] = value
    return result


def _anchor(raw, item, artifact_hash):
    if not isinstance(raw, dict) or raw.keys() - ANCHOR_FIELDS:
        raise ValueError(f"{item['id']}: campos de evidência histórica incompatíveis")
    page = raw.get("page")
    if type(page) is not int or page <= 0 or page not in item["paginas_pdf"]:
        raise ValueError(f"{item['id']}: página da evidência histórica sem ocorrência no catálogo")
    bbox = raw.get("bbox")
    if "bbox" in raw and (
        not isinstance(bbox, list) or len(bbox) != 4
        or any(type(n) not in (int, float) or not math.isfinite(n) for n in bbox)
        or bbox[0] > bbox[2] or bbox[1] > bbox[3]
    ):
        raise ValueError(f"{item['id']}: coordenadas inválidas na evidência histórica")
    for field in raw.keys() - {"page", "bbox"}:
        value = raw[field]
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise ValueError(f"{item['id']}: valor inválido para {field} na evidência histórica")
    return {
        "excerpt": item["text"], **raw,
        "source_id": item["source_id"], "artifact_sha256": artifact_hash,
    }


def _age_position(item, fields):
    label = fields.get("age_label")
    if not isinstance(label, str) or not label.strip() or len(label) > 500 or "\x00" in label:
        raise ValueError(f"{item['id']}: rótulo etário histórico inválido")
    positions = [position for position in item["positions"] if position["stage"] == "EI"]
    if len(positions) != 1:
        raise ValueError(f"{item['id']}: revisão etária sem posição única na EI")
    position = positions[0]
    interval = fields.keys() - {"age_label"}
    if not interval:
        return position, {key: value for key, value in fields.items() if position.get(key) is None}

    low, high = fields.get("age_min_months"), fields.get("age_max_months")
    if (interval != AGE_INTERVAL_FIELDS or type(low) is not int or type(high) is not int
        or not 0 <= low <= high <= 1800
        or fields.get("age_interval_origin") != "explicit_source_header_units_to_months"):
        raise ValueError(f"{item['id']}: intervalo etário histórico sem limites e origem explícitos")
    proof = fields["age_evidence"]
    if not isinstance(proof, list) or not proof:
        raise ValueError(f"{item['id']}: prova de intervalo etário histórico ausente")
    for entry in proof:
        if not isinstance(entry, dict) or entry.get("source_id") != item["source_id"]:
            raise ValueError(f"{item['id']}: fonte da prova etária histórica divergente")
        page, excerpt, section = entry.get("page"), entry.get("excerpt"), entry.get("section")
        if (not isinstance(excerpt, str) or not excerpt.strip() or "\x00" in excerpt
            or not ((type(page) is int and page > 0) or (isinstance(section, str) and section.strip()))):
            raise ValueError(f"{item['id']}: localizador ou trecho da prova etária histórica inválido")
    if position.get("age_min_months") not in (None, low) or position.get("age_max_months") not in (None, high):
        return position, {}
    if position.get("age_unknown_reason") and position.get("age_min_months") is None:
        fields = {"age_label": label}
    additions = {key: value for key, value in fields.items() if position.get(key) is None}
    if "age_evidence" in fields and position.get("age_evidence") == []:
        additions["age_evidence"] = proof
    return position, additions


class EIEvidence:
    """Apply a documentary delta only to the exact records it was checked against."""

    def __init__(self, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
        if not isinstance(data, dict):
            raise ValueError(f"{path.name}: revisão de evidências EI inválida")
        sources = data.get("fontes")
        records = data.get("registros")
        version = data.get("versao_schema")
        if type(version) is not int or version != 1 or not isinstance(sources, dict) or not isinstance(records, dict):
            raise ValueError(f"{path.name}: revisão de evidências EI inválida")
        if any(not isinstance(digest, str) or not SHA256.fullmatch(digest) for digest in sources.values()):
            raise ValueError(f"{path.name}: SHA-256 de documento inválido")
        self.sources = sources
        self.records = records
        self.applied = set()

    def apply(self, item: dict, artifact_hash: str) -> None:
        item_id = item["id"]
        if item_id not in self.records:
            return
        record = self.records[item_id]
        source_id = item["source_id"]
        if (item_id in self.applied or not isinstance(record, dict)
            or item.get("id_origem") != record.get("id_origem")
            or source_id != record.get("fonte_id")
            or self.sources.get(source_id) != artifact_hash
            or sorted(item["paginas_pdf"] or []) != record.get("paginas_pdf")
            or text_sha256(item["text"]) != record.get("texto_sha256")):
            raise ValueError(f"{item_id}: registro diverge da revisão de evidências EI")
        anchors = record.get("evidencias")
        if not isinstance(anchors, list) or not anchors:
            raise ValueError(f"{item_id}: evidências históricas ausentes")
        anchored = [_anchor(raw, item, artifact_hash) for raw in anchors]
        if {entry["page"] for entry in anchored} != set(item["paginas_pdf"]):
            raise ValueError(f"{item_id}: revisão de evidências EI não cobre todas as páginas")
        age_update = None
        if "campos_posicao" in record:
            age = record["campos_posicao"]
            if not isinstance(age, dict):
                raise ValueError(f"{item_id}: campos etários históricos inválidos")
            age_update = _age_position(item, age)
        evidence = [entry.copy() for entry in item["evidence"]]
        for anchor in anchored:
            same = next((entry for entry in evidence
                         if entry["page"] == anchor["page"] and entry["excerpt"] == anchor["excerpt"]
                         and all(entry.get(key) in (None, value) for key, value in anchor.items())), None)
            if same is None:
                evidence.append(anchor)
            else:
                same.update(anchor)
        item["evidence"] = evidence
        if age_update is not None:
            position, additions = age_update
            item["positions"] = [{**entry, **additions} if entry is position else entry
                                 for entry in item["positions"]]
        self.applied.add(item_id)

    def assert_complete(self) -> None:
        missing = self.records.keys() - self.applied
        if missing:
            raise ValueError(f"Revisão de evidências EI sem {len(missing)} registros, primeiro ID: {min(missing)}")
