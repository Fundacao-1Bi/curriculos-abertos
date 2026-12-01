"""Verify preservation of literal, line-wrapped uncoded competency text.

This proof does not normalize or adjudicate hyphenated words. It binds the
current base item to its uncoded source record and verifies each cited source
excerpt in its own primary PDF box.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from progressive_literal_text import exact_source_excerpt


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def make_uncoded_competency_literal_wrap_reviewer(root):
    root = Path(root)
    sidecar_path = root / 'data/manifests/uncoded/sp-eief-structured-v4-items.json'
    pdf_path = root / 'data/raw/SP/sp-curriculo-eief-isbn.pdf'

    def verify(item, source, sample):
        proof = sample.get('typographic_equivalence')
        if not isinstance(proof, dict) or proof.get('version') != 'preserved-uncoded-competency-line-wrap/1':
            return False
        try:
            side_bytes = sidecar_path.read_bytes()
            pdf_bytes = pdf_path.read_bytes()
            if (_sha(side_bytes) != proof.get('source_sidecar_sha256')
                    or _sha(pdf_bytes) != source.get('sha256')
                    or proof.get('pdf_sha256') != source.get('sha256')
                    or proof.get('item_id') != item.get('id')
                    or proof.get('text_sha256') != _sha(item.get('text', '').encode('utf-8'))
                    or item.get('source_id') != source.get('id')
                    or item.get('code') is not None
                    or sample.get('code') is not None
                    or item.get('uf') != 'SP'
                    or proof.get('position_origin') != 'explicit_original_competency_list_heading'):
                return False
            sidecar = json.loads(side_bytes)
            source_id = source['id']
            raw = [row for row in sidecar.get('items', [])
                   if f"ca:{source_id}:section:{row.get('key')}" == item['id']]
            if len(raw) != 1 or raw[0].get('text') != item.get('text') or raw[0].get('code') is not None:
                return False
            source_evidence = [row for row in raw[0].get('evidence', [])
                               if row.get('source_id') == source_id and type(row.get('page')) is int
                               and isinstance(row.get('excerpt'), str) and row['excerpt'].strip()]
            current_evidence = [row for row in item.get('evidence', [])
                                if row.get('source_id') == source_id and type(row.get('page')) is int
                                and isinstance(row.get('excerpt'), str) and row['excerpt'].strip()]
            if not source_evidence or source_evidence != proof.get('source_evidence'):
                return False
            if not all(any(row.get('page') == e.get('page') and row.get('excerpt') == e.get('excerpt')
                           and row.get('bbox') == e.get('bbox') for row in current_evidence)
                       for e in source_evidence):
                return False
            import pymupdf
            with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
                if sample.get('page') not in {e.get('page') for e in source_evidence}:
                    return False
                return all(exact_source_excerpt(e, pdf[e['page'] - 1].get_text('text'), pdf)
                           for e in source_evidence)
        except Exception:
            return False

    return verify
