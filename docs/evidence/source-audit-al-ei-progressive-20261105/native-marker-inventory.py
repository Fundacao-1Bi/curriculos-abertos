"""Inventário limitado de marcadores de EI no organizador AL (páginas físicas).

Somente leitura do PDF fixado; não interpreta células nem cria dados curriculares.
"""
import collections
import hashlib
import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[3]
PDF = ROOT / 'data/raw/AL/al-recal-ei-2019.pdf'
PDF_SHA256 = '2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11'
PATTERN = re.compile(r'\bEI\d{2}(?:EO|CG|TS|EF|ET)\d{2}\b')


def main():
    assert hashlib.sha256(PDF.read_bytes()).hexdigest() == PDF_SHA256
    doc = fitz.open(PDF)
    assert len(doc) == 144
    rows = []
    for page_number in range(83, 118):
        text = doc[page_number - 1].get_text('text')
        codes = PATTERN.findall(text)
        rows.append({'page': page_number, 'codes': codes, 'count': len(codes)})
    counts = collections.Counter(code for row in rows for code in row['codes'])
    result = {
        'source_id': 'al-recal-ei-2019', 'pdf_sha256': PDF_SHA256,
        'method': 'native-text-regex-independent-v1', 'physical_pages': [83, 117],
        'pattern': PATTERN.pattern, 'pages': rows, 'occurrences': sum(counts.values()),
        'unique_codes': len(counts),
        'repeated_codes': {k: v for k, v in sorted(counts.items()) if v > 1},
        'limits': ['Only recognized code patterns', 'Page range based on initial inspection',
                   'No geometry, source completeness, visual verification or candidate binding'],
    }
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
