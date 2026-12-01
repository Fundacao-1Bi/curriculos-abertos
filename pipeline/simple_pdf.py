"""Atualização incremental do catálogo v1 a partir da camada de texto de um PDF."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
UFS = "AC AL AM AP BA CE DF ES GO MA MG MS MT PA PB PE PI PR RJ RN RO RR RS SC SE SP TO".split()
# A leitura começa na célula/linha, conservando prefixos, extensões e sufixos locais.
CODE = re.compile(
    r"^[\s(•\[-]*(?P<code>(?:(?:" + "|".join(UFS) + r")[.-])?"
    r"(?P<stage>EI|EF|EM)(?:\d{2,3}[A-Z]{2,4}\d{2,4}|IF[A-Z]{2,6}\d{2,3}|(?:LGG|MAT|CNT|CHS)\d{3})"
    r"(?:[a-zA-Z0-9*]+|[./-][a-zA-Z0-9]+|\([a-z]\))*)(?=$|[\s):.,;\]–—-])"
)
HEADING = re.compile(r"^(?:habilidades?(?: (?:da |do |de )?(?:bncc|área|componente))?|objetivos? de aprendizagem(?: e desenvolvimento)?)\s*:?\s*$", re.I)
OTHER_FIELD = re.compile(r"^(?:objetos? de conhecimento|unidades? temáticas?|competências? específicas?|sugestões didáticas|orientações metodológicas)\b", re.I)


def statement(text):
    """Aceita uma ação no infinitivo no início do trecho; descarta índices e menções."""
    first = re.match(r"^(?:\([Rr]e\))?([A-Za-zÀ-ÿ]+)", text)
    return bool(first and first[1].lower().endswith(("ar", "er", "ir", "or", "ôr")) and len(text.split()) >= 4)


def candidates(block, stage, national):
    lines = [s.strip() for s in block.splitlines() if s.strip()]
    i = 0
    while i < len(lines):
        first = i
        match = CODE.match(lines[i])
        i += 1
        if not match or match["stage"] != stage:
            continue
        code = match["code"]
        words = [lines[first][match.end():].lstrip(" .:)-]–—")]
        while i < len(lines) and not (CODE.match(lines[i]) or OTHER_FIELD.match(lines[i]) or HEADING.match(lines[i])):
            words.append(lines[i])
            i += 1
        text = " ".join(" ".join(words).split())
        canonical = national.get(code)
        if statement(text) and text.endswith((".", "!", "?", "”", '"')):
            yield code, text, "curriculo"
        elif canonical and (
            (not text and first > 0 and HEADING.fullmatch(lines[first - 1]))
            or (statement(text) and canonical.casefold().startswith(text.casefold()))
        ):
            # Só a ocorrência é estadual; a redação da BNCC fica identificada.
            yield code, canonical, "bncc"


def extract(pdf, uf, stage, source_id, title, url, national):
    import pymupdf

    grouped = defaultdict(set)
    with pdf.open("rb") as stream:
        before = os.fstat(stream.fileno())
        digest = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
        with pymupdf.open(pdf) as document:
            for page in document:
                for block in page.get_text("blocks"):
                    if block[6] == 0:
                        for record in candidates(block[4], stage, national):
                            grouped[record].add(page.number + 1)
        after = pdf.stat()
        if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
            raise ValueError("O PDF mudou durante a leitura.")
    if not grouped:
        raise ValueError("Nenhuma habilidade reconhecida na camada de texto. A atualização anterior foi preservada.")
    source = {"id": source_id, "titulo": title, "url_oficial": url, "sha256": digest.hexdigest(), "edicao": None}
    rows = []
    for (code, text, origin), pages in sorted(grouped.items()):
        identity = json.dumps([source_id, code, text, origin], ensure_ascii=False).encode()
        suffix = hashlib.sha256(identity).hexdigest()[:20]
        rows.append({"id": f"{uf.lower()}-{stage.lower()}-pdf-{suffix}", "codigo": code, "texto": text,
                     "origem_texto": origin, "origem_codigo": "pdf", "anos": None, "componente": None,
                     "fonte_id": source_id, "paginas_pdf": sorted(pages)})
    return {"versao_schema": 1, "uf": uf, "etapa": stage, "fonte": source, "aprendizagens": rows}


def _edition_record(row, edition_id):
    """Use the versioned source ID in the record and its documentary locators."""
    original_id = row["fonte_id"]
    if original_id == edition_id:
        return row.copy()

    def bind(value):
        if isinstance(value, list):
            return [bind(child) for child in value]
        if isinstance(value, dict):
            return {key: edition_id if key == "source_id" and child == original_id else bind(child)
                    for key, child in value.items()}
        return value

    result = {**row, "fonte_id": edition_id}
    for field in ("evidencias", "posicoes"):
        if field in row:
            result[field] = bind(row[field])
    return result


def _revise_uncoded(old, row):
    """Retain the identified cell's documentation when a same-edition update is sparse."""
    item = {**old, **row}
    for field in ("anos", "componente", "faixa_etaria"):
        if not item.get(field) and old.get(field):
            item[field] = old[field]
    if "posicoes" not in row and any(old.get(k) != item.get(k) for k in ("anos", "componente", "faixa_etaria")):
        item.pop("posicoes", None)
    if "evidencias" not in row:
        if not row.get("paginas_pdf"):
            item["paginas_pdf"] = old["paginas_pdf"]
        elif set(row["paginas_pdf"]) != set(old["paginas_pdf"] or []):
            # A new page assignment cannot inherit boxes or locators from a different page.
            for field in ("evidencias", "localizador", "secao"):
                if field not in row:
                    item.pop(field, None)
    return item


def merge_records(previous, new, edition_id, same_edition):
    previous_by_id = {row["id"]: row for row in previous}
    old_by_key = defaultdict(list)
    old_by_code = defaultdict(list)
    new_by_code = defaultdict(list)
    new_by_key = defaultdict(list)
    for row in previous:
        if row["codigo"] is None:
            continue
        old_by_key[(row["codigo"], row["texto"])].append(row)
        old_by_code[row["codigo"]].append(row)
    for row in new:
        if row["codigo"] is None:
            continue
        new_by_code[row["codigo"]].append(row)
        new_by_key[(row["codigo"], row["texto"])].append(row)

    rows = []
    reused = set()
    for row in new:
        code = row["codigo"]
        if code is None:
            # Two cells can contain the same uncoded statement, even on the same page.
            # Only the supplied occurrence ID identifies a revision of an existing cell.
            item = _edition_record(row, edition_id)
            if same_edition and row["id"] in previous_by_id:
                item = _revise_uncoded(previous_by_id[row["id"]], item)
            rows.append(item)
            reused.add(row["id"])
            continue
        key = (code, row["texto"])
        matches = old_by_key[key]
        if len(new_by_key[key]) > 1:
            matches = [m for m in matches if m["origem_texto"] == row["origem_texto"]]
        if same_edition and matches:
            # Preserva os anos e IDs de ocorrências já localizadas. As páginas
            # novas podem pertencer a outro ano; têm uma ocorrência própria.
            pages = set(row["paginas_pdf"])
            for old in matches:
                if not old["paginas_pdf"] and len(matches) > 1:
                    continue
                known_pages = old["paginas_pdf"] or row["paginas_pdf"]
                item = {**old, "paginas_pdf": known_pages}
                if set(known_pages) <= set(row["paginas_pdf"]):
                    item["origem_texto"] = row["origem_texto"]
                    if "origem_codigo" in row:
                        item["origem_codigo"] = row["origem_codigo"]
                rows.append(item)
                pages.difference_update(known_pages)
                reused.add(old["id"])
            if pages:
                other_id = row["id"]
                if other_id in reused:
                    other_id += "-" + hashlib.sha256(str(sorted(pages)).encode()).hexdigest()[:12]
                item = _edition_record(row, edition_id)
                item.update(id=other_id, paginas_pdf=sorted(pages))
                if "evidencias" in item:
                    item["evidencias"] = [e for e in item["evidencias"] if e["page"] in pages]
                rows.append(item)
            continue
        if not same_edition and not matches and len(old_by_code[code]) == len(new_by_code[code]) == 1:
            matches = old_by_code[code]
        item = _edition_record(row, edition_id)
        if len(matches) == 1:
            item["id"] = matches[0]["id"]
        rows.append(item)
    if same_edition:
        rows.extend(old for old in previous if old["id"] not in reused)
    return rows


def apply_updates(uf, stage, rows, sources, updates_dir):
    """Aplica cada edição a uma única UF/etapa, preservando as demais fontes."""
    if not updates_dir:
        return rows
    for path in sorted(Path(updates_dir).glob(f"{uf.lower()}-{stage.lower()}-*.json")):
        patch = json.loads(path.read_text(encoding="utf-8"))
        source = patch["fonte"].copy()
        source_id = source["id"]
        new = patch["aprendizagens"]
        if (patch.get("versao_schema") != 1 or patch["uf"] != uf or patch["etapa"] != stage or
                not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", source_id) or
                not source_id.startswith(uf.lower()+"-") or path.stem != f"{uf.lower()}-{stage.lower()}-{source_id}" or
                not re.fullmatch(r"[a-f0-9]{64}", source["sha256"]) or not new or
                any(row["fonte_id"] != source_id for row in new)):
            raise ValueError(f"Atualização de fonte inconsistente: {path}")
        previous_source = sources.get(source_id, {})
        # Edições diferentes podem coexistir em outras etapas do mesmo currículo.
        edition_id = source_id
        if previous_source and source["sha256"] != previous_source["sha256"]:
            edition_id = f"{source_id}-{source['sha256'][:16]}"
        source["id"] = edition_id
        for key in ("titulo", "url_oficial", "edicao"):
            if not source.get(key) and key in previous_source and (key == "titulo" or edition_id == source_id):
                source[key] = previous_source[key]
        source["titulo"] = source.get("titulo") or source_id
        stored = sources.get(edition_id)
        if stored and stored["sha256"] != source["sha256"]:
            raise ValueError(f"Conflito de edição da fonte {edition_id}")
        sources[edition_id] = {**(stored or {}), **source}
        previous = [row for row in rows if row["fonte_id"] == edition_id]
        same_edition = bool(stored) and (edition_id == source_id or bool(previous))
        if edition_id != source_id and not previous:
            previous = [row for row in rows if row["fonte_id"] == source_id]
        rows = [row for row in rows if row["fonte_id"] not in (source_id, edition_id)]
        rows.extend(merge_records(previous, new, edition_id, same_edition))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("uf", type=str.upper, choices=UFS)
    parser.add_argument("etapa", type=str.upper, choices=("EI", "EF", "EM"))
    parser.add_argument("--id", help="ID da fonte. Para atualizar uma fonte, use o ID do catálogo.")
    parser.add_argument("--titulo")
    parser.add_argument("--url")
    parser.add_argument("--national", type=Path, default=ROOT/"data/catalogo/br")
    parser.add_argument("--output", type=Path, default=ROOT/"data/catalogo/atualizacoes")
    args = parser.parse_args()
    uf = args.uf.lower()
    stem = unicodedata.normalize("NFKD", args.pdf.stem).encode("ascii", "ignore").decode().lower()
    source_id = args.id or re.sub(r"[^a-z0-9]+", "-", stem).strip("-")
    if not source_id.startswith(uf+"-") and not args.id:
        source_id = f"{uf}-{source_id}"
    if not re.fullmatch(uf+r"-[a-z0-9]+(?:-[a-z0-9]+)*", source_id):
        parser.error("--id deve começar com a sigla da UF e conter letras minúsculas, números e hífens.")
    national = json.loads((args.national/f"bncc-{args.etapa.lower()}.json").read_text(encoding="utf-8"))
    try:
        patch = extract(args.pdf, args.uf, args.etapa, source_id, args.titulo, args.url, national)
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output/f"{uf}-{args.etapa.lower()}-{source_id}.json"
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        if (previous["fonte"]["id"], previous["uf"], previous["etapa"]) != (source_id, args.uf, args.etapa):
            parser.error(f"Identidade da atualização anterior divergente em {path}.")
        same_edition = previous["fonte"]["sha256"] == patch["fonte"]["sha256"]
        patch["aprendizagens"] = merge_records(previous["aprendizagens"], patch["aprendizagens"], source_id, same_edition)
        if same_edition:
            for key in ("titulo", "url_oficial", "edicao"):
                patch["fonte"][key] = patch["fonte"].get(key) or previous["fonte"].get(key)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.output, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            json.dump(patch, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    tmp.replace(path)
    print(f"{len(patch['aprendizagens'])} registros de {source_id} em {path}")


if __name__ == "__main__":
    main()
