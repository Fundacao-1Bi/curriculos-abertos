"""Recover evidence and age-position proposals from the pinned historical EI catalogue."""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.simple_bncc import wording_key
from pipeline.simple_ei_evidence import ANCHOR_FIELDS, text_sha256

CATALOGUE = ROOT / "data/catalogo/infantil"
MANIFEST = ROOT / "data/bundles/se-em-beta-two-scope-20261107-r1/snapshot.manifest.json"
MANIFEST_SHA256 = "2067c5262d8598ef5fc95defbf072b80f5b3501403fd0ea3fffe7d41f46e8400"
AGE_FIELDS = ("age_label", "age_min_months", "age_max_months", "age_interval_origin", "age_evidence")


def migration_text(item):
    code = item["code"]
    if not code:
        return item["text"]
    pattern = r"^\(?" + re.escape(code) + r"\)?\s+[-–:]?\s*"
    return re.sub(pattern, "", item["text"])


def historical_items(manifest):
    for part in manifest["parts"]:
        if part["kind"] != "items":
            continue
        digest = hashlib.sha256()
        path = ROOT / part["path"]
        with gzip.open(path, "rb") as stream:
            for line in stream:
                digest.update(line)
                if b'"EI"' in line:
                    yield json.loads(line)
        if digest.hexdigest() != part["decoded_sha256"]:
            raise ValueError(f"Conteúdo do shard histórico diverge do manifesto: {path}")


def collect(manifest, current_sources, current_items):
    historical_sources = {source["id"]: source["sha256"] for source in manifest["sources"]}
    evidence_records, age_records, admitted_sources = {}, {}, {}
    excluded = Counter()
    seen = set()
    for item in historical_items(manifest):
        row = current_items.get(item["id"])
        if row is None:
            continue
        item_id, source_id = row["id"], row["fonte_id"]
        if item_id in seen:
            raise ValueError(f"Ocorrência histórica repetida para {item_id}")
        seen.add(item_id)
        digest = historical_sources[item["source_id"]]
        if item["source_id"] != source_id or current_sources.get(source_id) != digest:
            excluded["fonte_ou_sha256_divergente"] += 1
            continue
        local_evidence = [entry for entry in item["evidence"]
                          if entry.get("source_id") == source_id and entry.get("page")]
        if {entry["page"] for entry in local_evidence} != set(row["paginas_pdf"]):
            excluded["paginas_divergentes"] += 1
            continue
        text_words = wording_key(row["texto"])
        if wording_key(migration_text(item)) != text_words:
            excluded["redacao_divergente"] += 1
            continue
        historical_anchors = []
        for entry in local_evidence:
            anchor = {key: value for key, value in entry.items()
                      if key in ANCHOR_FIELDS and value is not None and value != ""}
            if "excerpt" in anchor and wording_key(anchor["excerpt"]) == text_words:
                del anchor["excerpt"]
            historical_anchors.append(anchor)
        identity = {"id_origem": item["id"], "fonte_id": source_id,
                    "paginas_pdf": sorted(row["paginas_pdf"]), "texto_sha256": text_sha256(row["texto"])}
        evidence_records[item_id] = {**identity, "evidencias": historical_anchors}
        admitted_sources[source_id] = digest
        position, = [p for p in item["positions"] if p.get("stage") == "EI"]
        age = {field: position[field] for field in AGE_FIELDS if position.get(field) is not None}
        if age.get("age_label"):
            evidence_records[item_id]["campos_posicao"] = age
            age_records[item_id] = {**identity, "campos_posicao": age}
    excluded["sem_id_origem_no_acervo"] = len(current_items) - len(seen)
    return evidence_records, age_records, admitted_sources, dict(excluded)


def write(path, data):
    metadata = {key: value for key, value in data.items() if key != "registros"}
    header = json.dumps(metadata, ensure_ascii=False, sort_keys=True, indent=2)
    records = sorted(data["registros"].items())
    with path.open("x", encoding="utf-8") as stream:
        stream.write(header[:-2] + ',\n  "registros": {\n')
        for index, (item_id, record) in enumerate(records):
            body = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            comma = "," if index + 1 < len(records) else ""
            stream.write(f"    {json.dumps(item_id)}: {body}{comma}\n")
        stream.write("  }\n}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidencias", type=Path, required=True)
    parser.add_argument("--idades", type=Path)
    args = parser.parse_args()

    raw_manifest = MANIFEST.read_bytes()
    if hashlib.sha256(raw_manifest).hexdigest() != MANIFEST_SHA256:
        raise ValueError("SHA-256 do manifesto histórico não confere")
    manifest = json.loads(raw_manifest)
    catalogue_sources = json.loads((CATALOGUE / "fontes.json").read_text())
    current_sources = {source["id"]: source["sha256"] for source in catalogue_sources}
    current_items = {}
    for path in CATALOGUE.glob("bnccs-*-ei.json"):
        for row in json.loads(path.read_text())["aprendizagens"]:
            original_id = row["id_origem"]
            if original_id in current_items:
                raise ValueError(f"ID de origem repetido: {original_id}")
            current_items[original_id] = row

    evidence, ages, sources, excluded = collect(manifest, current_sources, current_items)
    origin = {"publicacao": manifest["id"], "manifesto": str(MANIFEST.relative_to(ROOT)),
              "sha256_manifesto": MANIFEST_SHA256}
    write(args.evidencias, {"versao_schema": 1, "origem": origin, "fontes": sources,
                            "excluidos": excluded, "registros": evidence})
    if args.idades:
        age_sources = {row["fonte_id"]: sources[row["fonte_id"]] for row in ages.values()}
        write(args.idades, {"versao_schema": 1, "origem": origin, "fontes": age_sources, "registros": ages})
    print(json.dumps({"evidencias": len(evidence), "idades": len(ages), "excluidos": excluded}))


if __name__ == "__main__":
    main()
