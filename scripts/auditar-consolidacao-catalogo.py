"""Compare an immutable catalogue revision with its published base."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path


def read_json(path):
    return json.loads(path.read_bytes())


def rows(manifest_path, manifest, kind):
    root = manifest_path.parent
    for part in manifest["parts"]:
        if part["kind"] == kind:
            with gzip.open(root / Path(part["path"]).relative_to("data/bundles"), "rt") as stream:
                for line in stream:
                    yield json.loads(line)


def profile(items):
    result = defaultdict(Counter)
    stage_fields = {
        "EI": ("component", "age_group"), "EF": ("component", "years", "area"),
        "EM": ("component", "years", "area"),
    }
    for item in items:
        stage = item["positions"][0]["stage"]
        counter = result[item["uf"], stage]
        counter["ocorrencias"] += 1
        counter["sem_codigo"] += item["code"] is None
        counter["sem_pagina"] += not any(e.get("page") for e in item["evidence"])
        counter["sem_caixa"] += not any(e.get("bbox") for e in item["evidence"])
        for field in stage_fields[stage]:
            counter[f"sem_{field}"] += not any(
                p.get(field) or (field == "age_group" and p.get("age_label")) for p in item["positions"]
            )
    return result


def compare(base_path, candidate_path):
    base, candidate = map(read_json, (base_path, candidate_path))
    base_items = {item["id"]: item for item in rows(base_path, base, "items")}
    candidate_items = {item["id"]: item for item in rows(candidate_path, candidate, "items")}
    base_relations = {r["id"]: r for r in rows(base_path, base, "relations")}
    candidate_relations = {r["id"]: r for r in rows(candidate_path, candidate, "relations")}
    if base_items.keys() - candidate_items.keys() or base_relations.keys() - candidate_relations.keys():
        raise ValueError("A revisão perdeu identificadores da publicação de origem")
    documentary_fields = ("id", "uf", "source_id", "code", "text", "associacao_bncc")
    for item_id, item in base_items.items():
        revised = candidate_items[item_id]
        if any(item.get(field) != revised.get(field) for field in documentary_fields):
            raise ValueError(f"Identidade documental alterada em {item_id}")
        if not set(item.get("code_aliases", [])).issubset(revised.get("code_aliases", [])):
            raise ValueError(f"Aliases anteriores perdidos em {item_id}")
        pages = {e["page"] for e in item["evidence"] if e["page"] is not None}
        if not pages.issubset(e["page"] for e in revised["evidence"]):
            raise ValueError(f"Páginas documentais perdidas em {item_id}")
    before = profile(base_items.values())
    after = profile(candidate_items.values())
    state_scopes = {key for key in before if key[0] != "BR"}
    if len(state_scopes) != 81 or state_scopes != {key for key in after if key[0] != "BR"}:
        raise ValueError("A comparação exige as três etapas nas 27 UFs")
    new = candidate_items.keys() - base_items.keys()
    changed_relations = sorted(
        key for key, row in base_relations.items()
        if any(value != candidate_relations[key].get(field) for field, value in row.items()
               if field != "evidence")
    )
    evidence_changes = sum(row["evidence"] != candidate_relations[key]["evidence"]
                           for key, row in base_relations.items())
    return {
        "base": {"id": base["id"], "sha256": hashlib.sha256(base_path.read_bytes()).hexdigest()},
        "candidata": {"id": candidate["id"], "sha256": hashlib.sha256(candidate_path.read_bytes()).hexdigest()},
        "ufs": len({uf for uf, _ in state_scopes}), "recortes_estaduais": len(state_scopes),
        "itens_preservados": len(base_items), "relacoes_preservadas": len(base_relations),
        "relacoes_reclassificadas": changed_relations,
        "relacoes_com_evidencia_atualizada": evidence_changes,
        "relacoes_novas": dict(sorted(Counter(
            candidate_relations[key]["method"] for key in candidate_relations.keys() - base_relations.keys()
        ).items())),
        "associacoes_df_preservadas": sum("associacao_bncc" in item for item in base_items.values()),
        "revisoes_posicionais": sum("revisao_posicao" in item for item in candidate_items.values()),
        "itens_existentes_enriquecidos": sum(
            item != candidate_items[item_id] for item_id, item in base_items.items()
        ),
        "novas_por_fonte_e_etapa": [
            {"fonte_id": source, "etapa": stage, "ocorrencias": count}
            for (source, stage), count in sorted(Counter(
                (candidate_items[key]["source_id"], candidate_items[key]["positions"][0]["stage"])
                for key in new
            ).items())
        ],
        "recortes": [
            {"uf": uf, "etapa": stage, "antes": dict(before[uf, stage]), "depois": dict(after[uf, stage])}
            for uf, stage in sorted(before)
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("candidata", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.base, args.candidata), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
