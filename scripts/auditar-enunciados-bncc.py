"""Compare EF/EM texts and report code-like strings inside state enunciados."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline.simple_states import UFS, _apply_text_revisions  # noqa: E402


OCR_DIGITS = "0-9OITLZS"
OCR_TO_DIGIT = str.maketrans("OITLZS", "011125")
EMBEDDED_CODE = re.compile(
    rf"(?<![A-Za-z0-9])(?:[A-Z]{{2}}-)?"
    rf"(?:EF|EM)[{OCR_DIGITS}]{{1,2}}[A-Z]{{2,3}}"
    rf"[{OCR_DIGITS}]{{1,3}}(?:[A-Z][A-Z0-9]*|[-./][A-Z0-9]+(?:/[A-Z]{{2}})?)?"
    rf"(?![A-Za-z0-9])"
)
LETTER_ONLY_LOCAL_CODE = re.compile(r"(?<![A-Za-z0-9])EF[0-9]{2}[A-Z]{4}(?:-[0-9]+)?(?![A-Za-z0-9])")


def comparable_text(text):
    normalized = unicodedata.normalize("NFD", text.casefold())
    return re.sub(r"[^a-z0-9]+", "", normalized)


def code_hits(text, national):
    for match in EMBEDDED_CODE.finditer(text):
        token = match[0]
        if not any(char.isdigit() for char in token):
            continue
        hit = {"trecho": token, "posicao": match.start()}
        stem = token.split("-", 1)[-1] if token[2] == "-" else token
        sizes = (8,) if stem.startswith("EF") else (10, 8)
        for size in sizes:
            subject_end = 7 if size == 10 else 6
            number = stem[subject_end:size]
            if not any(char.isdigit() for char in number):
                continue
            code = stem[:2] + stem[2:4].translate(OCR_TO_DIGIT) + stem[4:subject_end] + number.translate(OCR_TO_DIGIT)
            if code in national:
                hit["codigo_nacional_possivel"] = code
                break
        yield hit
    for match in LETTER_ONLY_LOCAL_CODE.finditer(text):
        if not EMBEDDED_CODE.fullmatch(match[0]):
            yield {"trecho": match[0], "posicao": match.start()}


def audit(state_dir, national_dir, *, apply_revisions):
    revisions_path = state_dir / "revisoes-texto.json"
    revisions = {"particoes": {}}
    catalog = {}
    if apply_revisions and revisions_path.exists():
        revisions = json.loads(revisions_path.read_text(encoding="utf-8"))
        catalog = {source["id"]: source for source in json.loads((state_dir / "fontes.json").read_text(encoding="utf-8"))}
    by_stage = {
        stage: json.loads((national_dir / f"bncc-{stage.lower()}.json").read_text(encoding="utf-8"))
        for stage in ("EF", "EM")
    }
    all_national_codes = {code for national in by_stage.values() for code in national}
    report = {}
    for stage, national in by_stage.items():
        normalized_by_code = {code: comparable_text(text) for code, text in national.items()}
        codes_by_text = defaultdict(list)
        for code, text in normalized_by_code.items():
            codes_by_text[text].append(code)
        counts_by_uf = {}
        with_codes, different_base, matches_other_base = [], [], []
        for uf in UFS:
            filename = f"bnccs-{uf.lower()}-{stage.lower()}.json"
            rows = json.loads((state_dir / filename).read_text(encoding="utf-8"))["aprendizagens"]
            rows = _apply_text_revisions(filename, rows, catalog, revisions)
            counts = Counter(registros=len(rows), codigos_base=0, divergencias_literais=0,
                             divergencias_apos_normalizacao=0, registros_com_codigos_no_texto=0)
            for row in rows:
                code, text = row["codigo"], row["texto"]
                identity = {key: row[key] for key in ("id", "codigo", "fonte_id", "paginas_pdf")}
                if code in national:
                    counts["codigos_base"] += 1
                    counts["divergencias_literais"] += text != national[code]
                    observed = comparable_text(text)
                    if observed != normalized_by_code[code]:
                        counts["divergencias_apos_normalizacao"] += 1
                        different_base.append(identity)
                        other_codes = codes_by_text.get(observed)
                        if other_codes:
                            matches_other_base.append({**identity, "outros_codigos": other_codes})
                hits = sorted(code_hits(text, all_national_codes), key=lambda hit: hit["posicao"])
                if hits:
                    counts["registros_com_codigos_no_texto"] += 1
                    with_codes.append({**identity, "ocorrencias": hits})
            counts_by_uf[uf] = dict(counts)
        total = Counter()
        for counts in counts_by_uf.values():
            total.update(counts)
        report[stage] = {"totais": dict(total), "por_uf": counts_by_uf, "codigos_no_texto": with_codes,
                         "base_divergente": different_base, "texto_igual_a_outro_codigo_base": matches_other_base}
    if revisions["particoes"]:
        raise ValueError("Há partições da revisão sem aplicação: " + ", ".join(revisions["particoes"]))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--estados", type=Path, default=ROOT / "data/catalogo/estados")
    parser.add_argument("--nacional", type=Path, default=ROOT / "data/catalogo/br")
    parser.add_argument("--sem-revisoes", action="store_true", help="Audita os arquivos de extração originais.")
    args = parser.parse_args()
    print(json.dumps(audit(args.estados, args.nacional, apply_revisions=not args.sem_revisoes), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
