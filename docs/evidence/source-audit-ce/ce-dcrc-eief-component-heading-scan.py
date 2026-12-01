#!/usr/bin/env python3
"""Locate literal EI field headings in the pinned CE EI/EF primary PDF."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[3]
SOURCE = "data/raw/CE/ce-dcrc-ei-ef-2019.pdf"
SOURCE_SHA256 = "0bebb123f293c102f1ce8e2da837ad1f9b238232314a60e2ee2bfab856356d19"
FIELDS = [
    "O eu, o outro e o nós",
    "Corpo, gestos e movimentos",
    "Traços, sons, cores e formas",
    "Escuta, fala, pensamento e imaginação",
    "Espaços, tempos, quantidades, relações e transformações",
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
    pages = {field: [] for field in FIELDS}
    for physical_page, page in enumerate(reader.pages, 1):
        text = norm(page.extract_text() or "")
        for field in FIELDS:
            if norm(field) in text:
                pages[field].append(physical_page)
    return {
        "schema": "ce-dcrc-eief-component-heading-scan/1",
        "method": "pypdf native text over every physical PDF page; normalized literal field heading search",
        "source": {"id": "ce-dcrc-ei-ef-2019", "path": SOURCE, "sha256": sha(pdf),
                   "physical_pages": len(reader.pages)},
        "fields": {field: {"physical_pages_with_literal_heading": hits,
                           "page_count": len(hits), "present": bool(hits)}
                   for field, hits in pages.items()},
        "limits": [
            "Heading presence confirms that the named EI field occurs in the source, not that the inventory of the whole document is complete.",
            "This scan does not census learning objectives, verify component coverage, reconcile normative parts, or accept a scope.",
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
                      "fields": {k: v["page_count"] for k, v in report["fields"].items()}}))
