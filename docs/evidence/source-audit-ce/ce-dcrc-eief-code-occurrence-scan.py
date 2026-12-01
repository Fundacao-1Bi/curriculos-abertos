#!/usr/bin/env python3
"""Count printed BNCC-style learning codes by physical page in the CE EI/EF PDF.

Independent source-side diagnostic only: this does not claim a full learning
census, assign all codes to components, or accept a CE scope.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[3]
SOURCE = "data/raw/CE/ce-dcrc-ei-ef-2019.pdf"
SOURCE_SHA256 = "0bebb123f293c102f1ce8e2da837ad1f9b238232314a60e2ee2bfab856356d19"
CODE = re.compile(r"(?:EI\d{2}[A-Z]{2}\d{2}|EF\d{2}[A-Z]{2,4}\d{2})(?:CE)?")
EI_GROUP = {"EO": "O eu, o outro e o nós", "EF": "Escuta, fala, pensamento e imaginação",
            "TS": "Traços, sons, cores e formas", "CG": "Corpo, gestos e movimentos",
            "ET": "Espaços, tempos, quantidades, relações e transformações"}
EF_GROUP = {"AR": "Arte", "CI": "Ciências", "EF": "Educação Física", "ER": "Ensino Religioso",
            "GE": "Geografia", "HI": "História", "LI": "Língua Inglesa",
            "LP": "Língua Portuguesa", "MA": "Matemática"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> dict:
    pdf_path = ROOT / SOURCE
    pdf_bytes = pdf_path.read_bytes()
    assert sha(pdf_bytes) == SOURCE_SHA256, "source PDF hash mismatch"
    reader = PdfReader(str(pdf_path), strict=False)
    by_code = collections.Counter()
    by_page = []
    code_pages = collections.defaultdict(list)
    stage_group = collections.Counter()
    unmatched_codes = collections.Counter()
    for page_no, page in enumerate(reader.pages, 1):
        text = unicodedata.normalize("NFKC", page.extract_text() or "").upper()
        compact = re.sub(r"(?<=\w)[\s\u00ad]+(?=\w)", "", text)
        hits = CODE.findall(compact)
        page_codes = collections.Counter(hits)
        if hits:
            by_page.append({"page": page_no, "code_occurrence_count": len(hits),
                            "distinct_code_count": len(page_codes), "codes": dict(sorted(page_codes.items()))})
        for code, count in page_codes.items():
            by_code[code] += count
            code_pages[code].append(page_no)
            if code.startswith("EI"):
                key = code[4:6]
                if key in EI_GROUP:
                    stage_group[("EI", EI_GROUP[key])] += count
                else:
                    unmatched_codes[code] += count
            elif code.startswith("EF"):
                key = code[4:6]
                if key in EF_GROUP:
                    stage_group[("EF", EF_GROUP[key])] += count
                else:
                    unmatched_codes[code] += count
    return {
        "schema": "ce-dcrc-eief-independent-code-occurrence-scan/1",
        "method": "pypdf native text extraction from each physical page; normalize line-wrap whitespace; count printed EI/EF code-shaped tokens and map known code prefixes to BNCC components",
        "source": {"id": "ce-dcrc-ei-ef-2019", "path": SOURCE, "sha256": sha(pdf_bytes),
                   "physical_pages": len(reader.pages)},
        "totals": {"code_occurrences": sum(by_code.values()), "distinct_codes": len(by_code),
                   "pages_with_code_occurrences": len(by_page)},
        "stage_component_occurrences": {f"{stage}|{component}": count
                                         for (stage, component), count in sorted(stage_group.items())},
        "unmapped_code_occurrences": dict(sorted(unmatched_codes.items())),
        "by_code": {code: {"occurrences": count, "physical_pages": code_pages[code]}
                    for code, count in sorted(by_code.items())},
        "by_page": by_page,
        "limits": [
            "A code-shaped token count is not a count of complete learning objectives and cannot establish the census unit.",
            "The scan does not reconcile component headings, uncoded objectives, source context blocks, normative parts, or visual table structure.",
            "No candidate items were used to derive the occurrence totals; no UF readiness is claimed.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, help="new report path relative to repository root")
    args = parser.parse_args()
    output = ROOT / args.output
    data = (json.dumps(main(), ensure_ascii=False, indent=2) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(data)
    report = json.loads(data)
    print(json.dumps({"report": args.output, "sha256": sha(data), "source": report["source"],
                      "totals": report["totals"], "stage_component_occurrences": report["stage_component_occurrences"],
                      "unmapped_codes": len(report["unmapped_code_occurrences"])}))
