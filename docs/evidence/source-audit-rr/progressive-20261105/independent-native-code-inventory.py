#!/usr/bin/env python3
"""Independent native-text marker inventory; no candidate or extraction output.

Unit: each printed objective marker, including malformed E103 prefix. Page
boundaries follow the pre-existing census and are not independently established.
This method cannot find unmarked objectives or text lost in the PDF layer.
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import fitz

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / 'data/raw/RR/rr-dcr-ei-ef.pdf'
CENSUS = ROOT / 'docs/evidence/source-audit-rr/independent-source-census-page-grid.json'
OUTPUT = ROOT / 'docs/evidence/source-audit-rr/progressive-20261105/independent-native-code-inventory.json'
PDF_SHA = 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
CENSUS_SHA = '5836ec0180b589ee5bca242890af43db4cc79d49b4292f2b92e7c8987f4d4544'
PATTERN = re.compile(r'\b(?:EI|E1|I1|E\s*I)[0-9OIl]{2}\s*[A-Z]{2}\s*[0-9OIl]{2}\b')

def digest(path):
    h = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()

def main():
    if digest(PDF) != PDF_SHA or digest(CENSUS) != CENSUS_SHA:
        raise SystemExit('Input hash mismatch')
    census = json.loads(CENSUS.read_text())
    anchors = Counter((v['page'], v['code']) for v in census['objective_code_anchors'])
    found = Counter()
    with fitz.open(PDF) as doc:
        for index in range(28, 99):  # Physical pages 29–99, inherited census scope.
            found.update((index + 1, match.group()) for match in PATTERN.finditer(doc[index].get_text()))
    def rows(values):
        return [{'page': page, 'marker': code, 'count': count} for (page, code), count in sorted(values.items())]
    result = {
        'status': 'diagnostic_not_census_acceptance',
        'actor': 'automated_independent_native_text_inventory',
        'scope_physical_pages': [29, 99],
        'pdf_sha256': PDF_SHA,
        'comparison_census_sha256': CENSUS_SHA,
        'regex': PATTERN.pattern,
        'native_markers': sum(found.values()),
        'census_anchors': sum(anchors.values()),
        'native_extra': rows(found - anchors),
        'census_missing_in_native': rows(anchors - found),
        'marker_occurrences': rows(found),
        'limits': ['Inherited page scope is not independently established', 'Does not detect unmarked objectives or missing native text', 'Does not verify text, field, age, layout, or source acceptance', 'Comparison census used after native inventory, so this is not a new blind census'],
    }
    encoded = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode()
    if '--verify' in sys.argv:
        if OUTPUT.read_bytes() != encoded:
            raise SystemExit('Report differs')
        print('Reproduced', sha256(encoded).hexdigest())
    else:
        with OUTPUT.open('xb') as stream:
            stream.write(encoded)
        print('Created', sha256(encoded).hexdigest())

if __name__ == '__main__':
    main()
