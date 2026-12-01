"""Count printed EI code occurrences, not learning coverage or unique objectives.

The document repeats the curriculum in two different layouts. Keep both
occurrence sets and flag disagreement; do not silently equate them by code.
"""
import collections
import hashlib
import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / 'data/raw/SC/sc-cb-eief-2019-atual.pdf'
SHA = '21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c'
OUT = Path(__file__).with_name('code-occurrences.json')
PATTERN = re.compile(r'\(EI0[1-3](?:ET|EF|TS|CG|EO)\d{2}\)')


def collect(doc, start, end):
    records = []
    for page_no in range(start, end + 1):
        page = doc[page_no - 1]
        text = page.get_text()
        for match in PATTERN.finditer(text):
            code = match.group()[1:-1]
            rectangles = [[round(float(v), 3) for v in rect]
                          for rect in page.search_for(match.group())]
            records.append({'physical_page': page_no, 'printed_code': code,
                            'matching_rectangles_on_page': rectangles})
    return records


def main():
    actual = hashlib.sha256(PDF.read_bytes()).hexdigest()
    if actual != SHA:
        raise ValueError('source hash mismatch')
    with fitz.open(PDF) as doc:
        a, b = collect(doc, 127, 141), collect(doc, 142, 155)
    ac, bc = collections.Counter(x['printed_code'] for x in a), collections.Counter(x['printed_code'] for x in b)
    result = {
        'source_id': 'sc-cb-eief-2019-atual', 'artifact_sha256': actual,
        'actor_type': 'automated', 'method': 'pymupdf-native-text-exact-parenthesized-code-scan',
        'unit': 'printed code occurrence within each appendix; not a unique learning',
        'appendix_a': {'pages': [127, 141], 'occurrences': len(a), 'distinct_codes': len(ac), 'rows': a},
        'appendix_b': {'pages': [142, 155], 'occurrences': len(b), 'distinct_codes': len(bc), 'rows': b},
        'codes_only_a': sorted(ac.keys() - bc.keys()),
        'codes_only_b': sorted(bc.keys() - ac.keys()),
        'repeated_codes_a': {k: v for k, v in sorted(ac.items()) if v > 1},
        'repeated_codes_b': {k: v for k, v in sorted(bc.items()) if v > 1},
        'limitations': [
            'Native text scan only; malformed, split, image-only or unparenthesized codes may be missing.',
            'No learning text, relationships, age or component position is validated by this scan.',
            'Rectangles are all matching hits on that page, not a unique row binding.',
            'Disagreement between appendices is unresolved; neither appendix is asserted complete.',
            'The scan is not a progressive census, sample approval, receipt or publication binding.'
        ]
    }
    with OUT.open('x', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        f.write('\n')


if __name__ == '__main__':
    main()
