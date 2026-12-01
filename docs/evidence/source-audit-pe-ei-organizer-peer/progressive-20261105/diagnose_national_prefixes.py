#!/usr/bin/env python3
"""Read-only PE/BNCC code diagnostic, not a mapping or ingestible delta."""
import hashlib
import json
import pathlib
import re
import sys
import fitz

ROOT = pathlib.Path(__file__).resolve().parents[4]
PINS = {
    'draft': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/missing-hierarchy-delta-draft-v2-20261105.json', 'e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9'),
    'national': ('data/raw/BR/bncc-dados/dados/bncc-2018/educacao-infantil.json', '80d35189eaec4053db95a2b550aceb3de747715eb0afcfe9f3ef9a27a86373a1'),
    'pdf': ('data/raw/PE/pe-curriculo-ei.pdf', 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
}

def sha(data): return hashlib.sha256(data).hexdigest()
def ws(text): return ' '.join(text.split())

def build():
    data = {key: (ROOT / path).read_bytes() for key, (path, _) in PINS.items()}
    if any(sha(data[key]) != expected for key, (_, expected) in PINS.items()):
        raise ValueError('input pin mismatch')
    draft = json.loads(data['draft'])
    national = json.loads(data['national'])['objetivos']
    national_by_code = {}
    for item in national:
        code = item['codigo']
        if code in national_by_code: raise ValueError('duplicate BNCC code')
        national_by_code[code] = item
    doc = fitz.open(stream=data['pdf'], filetype='pdf')
    pages = {str(n): ws(doc[n-1].get_text()) for n in (85, 86)}
    if 'O último par de números (01) indica a numeração do objetivo' not in pages['85'] or 'O último par de letras (PE) significa' not in pages['86']:
        raise ValueError('legend evidence changed')
    rows = []
    for wrapper in draft['items']:
        item = wrapper['postimage']
        if not item.get('code'): continue
        code = item['code']
        match = re.fullmatch(r'(EI\d\d(?:EO|CG|TS|EF|ET)\d\d)PE', code)
        target = national_by_code.get(match.group(1)) if match else None
        category = 'irregular_local_code' if not match else 'national_code_absent' if target is None else 'same_whitespace_normalized_text' if ws(item['text']) == ws(target['texto']) else 'different_whitespace_normalized_text'
        rows.append({'item_id': item['id'], 'local_code': code, 'local_text_sha256': sha(item['text'].encode()),
                     'tested_prefix': match.group(1) if match else None, 'diagnostic': category,
                     'national_text_sha256': sha(target['texto'].encode()) if target else None,
                     'national_locator': target['fonte']['localizador_pdf'] if target else None})
    if len(rows) != 44 or len({x['item_id'] for x in rows}) != 44: raise ValueError('unexpected objective set')
    counts = {category: sum(r['diagnostic'] == category for r in rows) for category in ('different_whitespace_normalized_text','same_whitespace_normalized_text','national_code_absent','irregular_local_code')}
    return {'status':'diagnostic_no_mapping', 'publication':draft['publication'], 'pins':{k:v[1] for k,v in PINS.items()},
            'script_sha256':sha(pathlib.Path(__file__).read_bytes()), 'legend_pages_physical':[85,86],
            'legend_observation':'The local document defines the objective number and PE suffix; the examined legend does not declare suffix removal as a national mapping rule.',
            'national_dataset_commit':'9c268978efa2aa250834c6a9edb6074432752838', 'counts':counts, 'objectives':rows,
            'limitations':['Whitespace-normalized textual difference is not a pedagogical or semantic verdict.', 'National data are a pinned licensed structured dataset, not an inspection of each national PDF location or ECA candidate item.', 'This probes only 44 proposed local objectives, not all PE objectives or all possible relations.', 'No declaration of national correspondence is inferred from matching code patterns, and no relation, corpus, receipt, or publication is created.', 'The source distribution chain and current applicability remain pending.']}

if __name__ == '__main__':
    result = (json.dumps(build(), ensure_ascii=False, indent=2) + '\n').encode()
    with open(sys.argv[1], 'xb') as output: output.write(result)
