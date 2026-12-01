"""Independent native-text marker inventory for PE EI, not a completeness receipt.

Unit: one printed objective identifier per physical table cell.  Enumerates
the declared page range before comparing to the earlier cell inventory.
Does not use the existing extraction adapter or the ECA candidate.
"""
import collections
import hashlib
import json
import pathlib
import re

import fitz

ROOT = pathlib.Path(__file__).resolve().parents[4]
HERE = pathlib.Path(__file__).resolve().parent
PDF = ROOT / 'data/raw/PE/pe-curriculo-ei.pdf'
CENSUS = HERE.parent / 'primary-census.json'
OUTPUT = HERE / 'independent-marker-inventory-20261105.json'
PINS = {
    'pdf': 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3',
    'census': 'f7dd4d6d796172f36f808b717304a5064fea203b7f9aac9b350630739808ff00',
}

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    pins = {'pdf': sha(PDF), 'census': sha(CENSUS)}
    if pins != PINS:
        raise ValueError('Input identity changed')
    prior = json.loads(CENSUS.read_text())
    doc = fitz.open(PDF)
    pattern = re.compile(r'\(?\b(EI[A-Z0-9 ]{3,25}PE)\)')
    found = []
    for page_number in range(87, 118):
        text = doc[page_number - 1].get_text()
        for m in pattern.finditer(text):
            found.append({'page': page_number, 'code_original': m.group(1).strip(),
                          'opening_parenthesis_present_in_text_layer': m.group(0).startswith('(')})
    expected = collections.Counter((row['page'], row['code_original']) for row in prior['cells'])
    actual = collections.Counter((row['page'], row['code_original']) for row in found)
    report = {
        'status': 'native_text_marker_diagnostic_not_receipt', 'source_id': 'pe-curriculo-ei',
        'pins': pins, 'unit': 'one printed objective identifier in a table cell',
        'physical_pdf_pages': [87, 117], 'marker_count': len(found),
        'counts_by_page': dict(sorted(collections.Counter(str(x['page']) for x in found).items(), key=lambda x: int(x[0]))),
        'markers': found,
        'comparison': {'prior_count': sum(expected.values()),
                       'markers_only_in_pdf': [{'page': p, 'code_original': c} for p, c in (actual-expected).elements()],
                       'markers_only_in_prior': [{'page': p, 'code_original': c} for p, c in (expected-actual).elements()]},
        'limitations': ['Only text-layer identifier patterns ending PE) were counted; unmarked objectives and malformed identifiers can be missed.',
                        'Counts do not verify full objective text, column, age, ECA item, provenance or official currency.',
                        'Page range follows the earlier inventory, so does not independently establish the complete source extent.',
                        'No candidate, receipt, publication or gate was changed.']}
    with OUTPUT.open('x') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
        f.write('\n')
    print(json.dumps({'path': str(OUTPUT.relative_to(ROOT)), 'sha256': sha(OUTPUT),
                      'markers': len(found), 'extra': sum((actual-expected).values()),
                      'missing': sum((expected-actual).values())}))

if __name__ == '__main__':
    main()
