"""Consolidate the editable Brazilian curriculum catalogue into the portal's native publication."""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from distribution import file_hash, write_publication

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data/catalogo"


def summarize(items):
    result = {}
    by_stage = {}
    for item in items:
        stage = item["positions"][0]["stage"]
        counts = by_stage.setdefault(stage, Counter())
        counts[item["uf"]] += 1
    for stage, counts in sorted(by_stage.items()):
        result[stage] = {
            "ufs": len(counts), "registros": sum(counts.values()),
            "por_uf": dict(sorted(counts.items())),
        }
    return result


def consolidate(state_dir, national_dir, infant_dir, updates_dir, *, associations_path=None,
                positions_path=None, advertise=True):
    from simple_bncc import code_relations, load_bncc
    from simple_states import load_states

    state_sources, states, coverage = load_states(
        state_dir, infant_dir, updates_dir, associations_path=associations_path,
        positions_path=positions_path,
    )
    national_sources, national = load_bncc(national_dir)
    relations = code_relations(national, states)
    summary = summarize(states)
    schema = "data/schema/1.1.0.json"
    metadata = {
        "schema_version": "1.1.0", "schema_path": schema, "schema_sha256": file_hash(ROOT / schema),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "extraction_revision": "catalogo-simples-v1", "mapping_revision": "referencia-por-codigo-v1",
        "publication_kind": "catalogo_curricular", "national_release_ready": False,
        "coverage_statement": "Contagens de registros disponíveis por UF e etapa. A cobertura de cada documento pode ser parcial.",
        "sources": state_sources + national_sources, "coverage": coverage, "catalogue_summary": summary,
        "rights": {"national_vocabulary": "bncc.dev (Profy), CC BY 4.0. Atribuição e revisão por fonte.",
                   "state_texts": "Direitos dos titulares e condições de cada documento estadual."},
        "changelog": [{"type": "catalogue_consolidation",
                       "description": "Consolidação dos registros estaduais com o vocabulário nacional e vínculos por código."}],
    }
    manifest, _, _, pointer = write_publication(
        ROOT, metadata, states + national, relations, advertise=advertise
    )
    return {"publicacao": manifest["id"], "arquivo": pointer["path"], "estaduais": summary,
            "registros_nacionais": len(national), "relacoes": len(relations),
            "bytes_comprimidos": pointer["total_compressed_bytes"]}


def main():
    parser = argparse.ArgumentParser(description="Gera a publicação nacional do Currículos Abertos.")
    parser.add_argument("--input", type=Path, default=CATALOG / "estados", help="Diretório JSON v1 de EF e EM.")
    parser.add_argument("--national", type=Path, default=CATALOG / "br", help="Vocabulários nacionais por etapa.")
    parser.add_argument("--infantil", type=Path, default=CATALOG / "infantil", help="Catálogo estadual de Educação Infantil.")
    parser.add_argument("--updates", type=Path, help="Revisões de PDF por fonte. Para as entradas locais, usa data/catalogo/atualizacoes.")
    parser.add_argument("--skip-df-associations", action="store_true",
                        help="Dispensa o overlay do DF ao reconstruir uma base histórica.")
    parser.add_argument("--private", action="store_true",
                        help="Gera e verifica a edição sem atualizar data/bundles/latest.json.")
    args = parser.parse_args()
    updates = args.updates
    if updates is None and args.input.resolve() == (CATALOG / "estados").resolve():
        updates = CATALOG / "atualizacoes"
    if args.updates and not args.updates.is_dir():
        parser.error(f"Diretório de atualizações inexistente: {args.updates}")
    associations_path = CATALOG / "associacoes-df.json"
    if args.skip_df_associations or not associations_path.is_file():
        associations_path = None
    positions_path = args.input.resolve().parent / "revisoes-posicao.json"
    if not positions_path.is_file():
        positions_path = None
    # The shard writer and latest pointer must have a single writer per bundle directory.
    bundle_dir = ROOT / "data/bundles"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(bundle_dir, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        started = time.monotonic()
        report = consolidate(
            args.input, args.national, args.infantil, updates, associations_path=associations_path,
            positions_path=positions_path, advertise=not args.private,
        )
        report["segundos"] = round(time.monotonic() - started, 2)
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
