#!/usr/bin/env python3
"""Locate the four FGB area headings in the pinned PA EM primary PDF."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[3]
SOURCE = "data/raw/PA/pa-dcepa-em.pdf"
SOURCE_SHA256 = "bff37d64789c84cc94b50b55a559fcf84b21b02c30ea38766588b5dba68f316e"
AREAS = [
    "Linguagens e suas Tecnologias",
    "Matemática e suas Tecnologias",
    "Ciências da Natureza e suas Tecnologias",
    "Ciências Humanas e Sociais Aplicadas",
]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def norm(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", value)


def main() -> dict:
    path = ROOT / SOURCE
    pdf = path.read_bytes()
    assert sha(pdf) == SOURCE_SHA256, "source PDF hash mismatch"
    reader = PdfReader(str(path), strict=False)
    pages = {area: [] for area in AREAS}
    for physical_page, page in enumerate(reader.pages, 1):
        text = norm(page.extract_text() or "")
        for area in AREAS:
            if norm(area) in text:
                pages[area].append(physical_page)
    return {
        "schema": "pa-dcepa-em-area-heading-scan/1",
        "method": "pypdf native text over every physical page; normalized literal FGB area-heading search",
        "source": {"id": "pa-dcepa-em", "path": SOURCE, "sha256": sha(pdf),
                   "physical_pages": len(reader.pages)},
        "areas": {area: {"physical_pages_with_literal_heading": hits,
                         "page_count": len(hits), "present": bool(hits)}
                  for area, hits in pages.items()},
        "limits": [
            "Heading presence confirms the FGB area names occur in the source; it does not establish complete component inventory or learning census.",
            "The scan does not decide where itineraries, contexts, Portuguese-specific records, or normative parts belong.",
            "No candidate or UF readiness claim is made.",
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    output = ROOT / args.output
    data = (json.dumps(main(), ensure_ascii=False, indent=2) + "\n").encode()
    with output.open("xb") as stream:
        stream.write(data)
    report = json.loads(data)
    print(json.dumps({"report": args.output, "sha256": sha(data), "source": report["source"],
                      "areas": {k: v["page_count"] for k, v in report["areas"].items()}}))
