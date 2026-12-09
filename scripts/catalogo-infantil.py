"""Reaproveita objetivos e direitos de EI de uma publicação já extraída."""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MANIFEST = ROOT / "data/bundles/se-em-beta-two-scope-20261107-r1/snapshot.manifest.json"
AM_CODE_CELLS = ROOT / "data/manifests/uncoded/am-primary-code-references-ei.json"


def read_json(path):
    return json.loads(path.read_text("utf-8"))


def write_json(path, value):
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", "utf-8")
    temporary.replace(path)


def word_key(text):
    return "".join(c for c in unicodedata.normalize("NFD", text).lower() if c.isalpha())


def amazonas_objective(item, source_hash, national_codes, code_cells):
    # Nas tabelas digitalizadas de AM há também explicações ao professor. O
    # enunciado integral e os pixels do código na mesma célula identificam o objetivo.
    code = national_codes.get(word_key(item["text"]))
    for evidence in item["evidence"]:
        if evidence.get("source_id") != item["source_id"] or not evidence.get("bbox"):
            continue
        left, top, right, bottom = evidence["bbox"]
        for x, y in code_cells.get((source_hash, evidence["page"], code), []):
            if left <= x <= right and top <= y <= bottom:
                return code
    return None


def convert(item, sources, national_codes, code_cells):
    source_id = item["source_id"]
    kind = item["kind"]
    if kind != "objetivo_aprendizagem" and not (
        source_id == "rj-doc-eief-2019" and kind == "direito_aprendizagem"
    ):
        return None
    positions = [p for p in item["positions"] if p.get("stage") == "EI"]
    if item["uf"] == "BR" or not positions:
        return None
    if len(positions) != 1:
        raise ValueError(f"Posições de EI ambíguas em {item['id']}")
    evidence = [e for e in item["evidence"] if e.get("source_id") == source_id and e.get("page")]
    if not evidence:
        return None

    code = item["code"]
    text = " ".join(item["text"].split())
    if code:
        text = re.sub(r"^\(?" + re.escape(code) + r"\)?\s+[-–:]?\s*", "", text)
    # Fragmentos como "MG)", linhas que colaram outras colunas com códigos e
    # quadros que misturam o enunciado com atividades não são definições isoladas.
    if (len(text.split()) < 2 or re.search(r"EI\d{2}[A-Z]{2}\d{2}", text)
            or re.search(r"●|Computação (?:des)?plugada\s*:|Finalidade principal\s*:", text, re.I)):
        return None
    if source_id == "am-rca-ei":
        code = amazonas_objective(item, sources[source_id]["sha256"], national_codes, code_cells)
        if not code:
            return None
    pos = positions[0]
    native_id = item["id"]
    stable_id = hashlib.sha256(native_id.encode()).hexdigest()[:20]
    return {
        "id": f"{item['uf'].lower()}-ei-{stable_id}",
        "id_origem": native_id,
        "tipo": kind,
        "codigo": code,
        "texto": text,
        "origem_texto": "curriculo",
        "componente": pos.get("component"),
        "anos": [],
        "faixa_etaria": pos.get("age_group"),
        "fonte_id": source_id,
        "paginas_pdf": sorted({e["page"] for e in evidence}),
    }


def run(manifest_path, output, national_path):
    manifest = read_json(manifest_path)
    sources = {s["id"]: s for s in manifest["sources"]}
    national_codes = {word_key(text): code for code, text in read_json(national_path).items()}
    cells = defaultdict(list)
    reviewed = read_json(AM_CODE_CELLS)
    for cell in reviewed["items"]:
        left, top, right, bottom = cell["evidence"][0]["bbox"]
        key = (reviewed["artifact_sha256"], cell["page"], cell["code"])
        cells[key].append(((left + right) / 2, (top + bottom) / 2))

    by_uf = defaultdict(list)
    for part in manifest["parts"]:
        if part["kind"] != "items":
            continue
        # Ler as partes por fluxo evita materializar o corpus histórico em memória.
        with gzip.open(ROOT / part["path"], "rb") as lines:
            for line in lines:
                if b'"EI"' not in line:
                    continue
                item = json.loads(line)
                row = convert(item, sources, national_codes, cells)
                if row:
                    by_uf[item["uf"]].append(row)

    expected = set("AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split())
    if set(by_uf) != expected:
        raise ValueError(f"UFs de EI ausentes ou inesperadas: {sorted(expected ^ set(by_uf))}")
    output.mkdir(exist_ok=True, parents=True)
    source_ids = set()
    for uf, records in sorted(by_uf.items()):
        records.sort(key=lambda r: r["id"])
        if len({r["id"] for r in records}) != len(records):
            raise ValueError(f"ID de EI repetido em {uf}")
        source_ids.update(r["fonte_id"] for r in records)
        write_json(output / f"bnccs-{uf.lower()}-ei.json", {
            "versao_schema": 1, "uf": uf, "etapa": "EI", "aprendizagens": records,
        })

    source_rows = []
    for source_id in sorted(source_ids):
        source = sources[source_id]
        source_rows.append({
            "id": source_id, "titulo": source["title"], "edicao": source.get("edition"),
            "emissor": source["issuer"],
            "url_oficial": source.get("artifact_url") or source["official_url"],
            "sha256": source["sha256"],
        })
    write_json(output / "fontes.json", source_rows)
    print(json.dumps({"publicacao_origem": manifest["id"], "fontes": len(source_rows),
                      "total": sum(map(len, by_uf.values())),
                      "registros_por_uf": {uf: len(by_uf[uf]) for uf in sorted(by_uf)}}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--output", type=Path, default=ROOT / "var/catalogo-infantil-historico",
                        help="Diretório para a reprodução da seleção histórica de EI.")
    parser.add_argument("--bncc-ei", type=Path, default=ROOT / "data/catalogo/br/bncc-ei.json")
    args = parser.parse_args()
    run(args.manifest, args.output, args.bncc_ei)
