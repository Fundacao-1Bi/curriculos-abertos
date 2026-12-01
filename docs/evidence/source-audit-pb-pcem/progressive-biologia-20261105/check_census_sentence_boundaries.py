#!/usr/bin/env python3
"""Bounded diagnostic of sentence-like boundaries in an existing census.

This does not extract a document or establish editorial segmentation.
"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PATH = HERE / 'primary-paragraph-census.json'
PIN = '36f74e7e6e4262b4e8f90aa7d2472f50a271c6512dcc019f6c54d03bf86d533d'

def build():
    raw = PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError('census checksum differs')
    data = json.loads(raw)
    units = data['units']
    if len(units) != data['count'] or len(units) != 114:
        raise ValueError('unexpected census size')
    boundary = re.compile(r'[.;]\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])')
    matches = []
    for unit in units:
        text = unit['text']
        positions = [m.start() for m in boundary.finditer(text)]
        if positions:
            matches.append({'id': unit['id'], 'page': unit['start_page'],
                            'text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                            'offsets': positions})
    return {'schema': 'pb-biology/census-boundary-diagnostic-v1',
            'input_sha256': PIN, 'unit_count': len(units),
            'rule': r'[.;]\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ])', 'matches': matches,
            'limitations': ['heuristic only; no PDF inspection or proof of completeness',
                            'does not infer pedagogical units or normalize source',
                            'covers only the previously defined census']}

if __name__ == '__main__':
    print(json.dumps(build(), ensure_ascii=False, indent=2))
