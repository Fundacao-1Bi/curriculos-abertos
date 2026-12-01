#!/usr/bin/env python3
"""Render the pinned pages needed for the EM13LP40 position review."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
PDF = ROOT / "data/raw/SP/sp-curriculo-em-isbn.pdf"
PDF_SHA256 = "e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04"
OUT = Path(__file__).resolve().parent / "lgg-position-review-EM13LP40"
sha = lambda data: hashlib.sha256(data).hexdigest()

if sha(PDF.read_bytes()) != PDF_SHA256:
    raise SystemExit("SP EM source PDF does not match the pinned artifact")
OUT.mkdir(exist_ok=False)
rows = []
with pymupdf.open(PDF) as document:
    for page_no in range(68, 90):
        page = document[page_no - 1]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), colorspace=pymupdf.csRGB,
                              alpha=False)
        png = pix.tobytes("png")
        path = OUT / f"page-{page_no:03d}.png"
        path.write_bytes(png)
        rows.append({
            "page": page_no,
            "native_text_sha256": sha(page.get_text("text").encode("utf-8")),
            "image_path": str(path.relative_to(ROOT)),
            "image_sha256": sha(png),
            "render": {
                "method": "pymupdf-rgb-144dpi-v1",
                "width": pix.width,
                "height": pix.height,
                "samples_sha256": sha(pix.samples),
            },
        })
manifest = {
    "schema": "sp-em-position-review-render-set/1",
    "source_path": str(PDF.relative_to(ROOT)),
    "source_sha256": PDF_SHA256,
    "pages": rows,
}
(OUT / "render-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False,
                                                        indent=2) + "\n")
print(json.dumps({"page_count": len(rows), "first_page": rows[0],
                  "last_page": rows[-1], "manifest": str((OUT / "render-manifest.json").relative_to(ROOT))},
                 ensure_ascii=False, indent=2))
