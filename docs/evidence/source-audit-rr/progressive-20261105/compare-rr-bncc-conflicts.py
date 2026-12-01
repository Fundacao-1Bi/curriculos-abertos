#!/usr/bin/env python3
"""Bounded textual comparison, not a state-code correction or relation receipt."""
import hashlib
import json
import re
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
RR = ROOT / 'data/raw/RR/rr-dcr-ei-ef.pdf'
BR = ROOT / 'data/raw/BR/br-bncc-2018.pdf'
PINS = {
    RR: 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112',
    BR: '81cd44ba5444ff1e8ff7b82d83512a49de9ce54efa72c4d285a452d3321128a4',
}

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def norm(text):
    return re.sub(r'\s+', ' ', text).strip()

def between(text, start, end):
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f'ambiguous anchor: {start!r} or {end!r}')
    return norm(text.split(start, 1)[1].split(end, 1)[0])

def main():
    for path, expected in PINS.items():
        if digest(path) != expected:
            raise ValueError('PDF pin mismatch')
    with fitz.open(RR) as rr, fitz.open(BR) as br:
        rr45, rr78, rr95 = (rr[p-1].get_text() for p in (45, 78, 95))
        br49, br53 = (br[p-1].get_text() for p in (49, 53))
    first = between(rr45, '(EI01ET01)', 'Os bebês aprendem')
    rr_body = between(rr78, '(EI01ET01)', 'Participar de')
    br_body = between(br49, '(EI03CG01)', '(EI01CG02)')
    rr_measures = between(rr95, '(E103ET04)', 'Brincar')
    br_measures = between(br53, '(EI03ET04)', '(EI01ET05)')
    assert rr_body == br_body
    assert rr_measures != br_measures
    assert all(x in rr78 for x in ('3º GRUPO DE FAIXA ETARIA', 'CORPO, GESTOS E MOVIMENTOS'))
    assert all(x in rr45 for x in ('1º GRUPO DE FAIXA ETÁRIA', 'ESPAÇO, TEMPO, QUANTIDADES'))
    result = {
        'status': 'documentary-comparison-not-correction-or-relation',
        'pdf_sha256': {'rr': PINS[RR], 'bncc_local': PINS[BR]},
        'official_bncc_url': 'https://basenacionalcomum.mec.gov.br/images/BNCC_EI_EF_110518_versaofinal_site.pdf',
        'comparison': [
            {'rr_page_physical': 45, 'rr_literal_code': 'EI01ET01', 'rr_text': first,
             'rr_field': 'ESPAÇO, TEMPO, QUANTIDADES', 'rr_group': '1º',
             'bncc_reference': 'EI01ET01', 'note': 'Distinct occurrence; do not merge by code.'},
            {'rr_page_physical': 78, 'rr_literal_code': 'EI01ET01', 'rr_text': rr_body,
             'rr_field': 'CORPO, GESTOS E MOVIMENTOS', 'rr_group': '3º',
             'bncc_page_physical': 49, 'bncc_reference': 'EI03CG01',
             'bncc_text': br_body, 'whitespace_normalized_text_equal': True,
             'note': 'Candidate national reference, not authority to replace the printed RR code.'},
            {'rr_page_physical': 95, 'rr_literal_code': 'E103ET04', 'rr_text': rr_measures,
             'rr_group': '3º', 'bncc_page_physical': 53, 'bncc_reference': 'EI03ET04',
             'bncc_text': br_measures, 'whitespace_normalized_text_equal': False,
             'note': 'Related subject and wording; RR has punctuation differences. Preserve RR text and code.'},
        ],
        'limitations': ['National reference does not establish a state erratum or editorial intent.',
                        'No relation, candidate, receipt or source record was modified.',
                        'Comparisons rely on PDF text layers and bounded visual review, not a complete census.'],
    }
    out = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode()
    path = HERE / 'rr-bncc-conflicts-comparison-20261105.json'
    if path.exists() and path.read_bytes() != out:
        raise ValueError('immutable output differs; choose a new name')
    path.write_bytes(out)
    print(hashlib.sha256(out).hexdigest())

if __name__ == '__main__':
    main()
