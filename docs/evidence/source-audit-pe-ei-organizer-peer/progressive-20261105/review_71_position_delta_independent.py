#!/usr/bin/env python3
"""Independent, non-mutating review of the 71 PE EI position proposals.

The unit is one whole coded learning objective. This reads only the pinned
manifest, two item shards, PDF, sidecar and proposal; it never creates a bundle.
"""
from collections import Counter
from pathlib import Path
import copy, gzip, hashlib, json, re, unicodedata
import fitz

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PINS = {
    'delta': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/position-delta-proposal.json', '0a396be9182dca679c6582b84b9de39b7568e2ae2a6f3dd1798014a758496ec6'),
    'manifest': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json', 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
    'pdf': ('data/raw/PE/pe-curriculo-ei.pdf', 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
    'sidecar': ('data/manifests/uncoded/pe-ei-objectives-items.json', '3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5'),
}

def sha(data): return hashlib.sha256(data).hexdigest()
def canonical(data): return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
def normalized(text): return re.sub(r'\s+', '', unicodedata.normalize('NFC', text)).casefold()
def pinned(name):
    path, expected = PINS[name]
    data = (ROOT / path).read_bytes()
    if sha(data) != expected: raise ValueError('pin mismatch: ' + name)
    return data

def review():
    delta, manifest, pdf, sidecar = (pinned(name) for name in ('delta', 'manifest', 'pdf', 'sidecar'))
    delta, manifest, sidecar = json.loads(delta), json.loads(manifest), json.loads(sidecar)
    if delta['publication'] != manifest['id'] or delta['count'] != 71: raise ValueError('scope mismatch')
    parts = {p['path']: p for p in manifest['parts']}
    selected = {}
    for observed in delta['parts']:
        part = parts[observed['path']]
        raw = (ROOT / part['path']).read_bytes()
        if len(raw) != part['bytes'] or sha(raw) != part['sha256']: raise ValueError('compressed part mismatch')
        decoded = gzip.decompress(raw)
        if len(decoded) != part['decoded_bytes'] or sha(decoded) != part['decoded_sha256']: raise ValueError('decoded part mismatch')
        rows = [json.loads(line) for line in decoded.splitlines()]
        if len(rows) != part['records']: raise ValueError('part count mismatch')
        for row in rows:
            if row['id'] in selected: raise ValueError('duplicate item ID')
            selected[row['id']] = row
    source = {}
    for row in sidecar:
        if row.get('kind') == 'objetivo_aprendizagem':
            if row['code'] in source: raise ValueError('duplicate sidecar code')
            source[row['code']] = row
    doc = fitz.open(stream=pdf, filetype='pdf')
    strata, seen = Counter(), set()
    for change in delta['patch']:
        item = selected[change['item_id']]
        src = source[change['code']]
        if item['id'] in seen: raise ValueError('duplicate patch')
        seen.add(item['id'])
        if item['source_id'] != 'pe-curriculo-ei' or item['code'] != src['code'] or item['code'] != change['code'] or item['kind'] != 'objetivo_aprendizagem': raise ValueError('item identity mismatch')
        if sha(canonical(item)) != change['preimage_sha256'] or sha(item['text'].encode()) != change['text_sha256']: raise ValueError('preimage mismatch')
        if item['positions'] != change['before_positions'] or len(item['positions']) != 1 or len(change['after_positions']) != 1: raise ValueError('position count mismatch')
        before, after, ref = item['positions'][0], change['after_positions'][0], src['positions'][0]
        if before.get('age_group') is not None or after['age_group'] != ref['age_group'] or after['component'] != ref['component'] or after['stage'] != 'EI': raise ValueError('position binding mismatch')
        # A position-only delta must preserve every earlier structural field
        # except the explicit origin/note and newly supplied source evidence.
        for key in ('stage', 'area', 'component', 'period', 'year_label', 'years'):
            if before.get(key) != after.get(key): raise ValueError('unrelated position changed')
        proof, header = src['evidence'][0], src['source_context']['field_header_evidence']
        page = src['page']
        if page != change['page'] or after['position_evidence'] != ref['position_evidence'] or after['component_heading_evidence'] != header: raise ValueError('source locator mismatch')
        body = doc[page-1].get_text('text', clip=fitz.Rect(proof['bbox']))
        heading = doc[header['page']-1].get_text('text', clip=fitz.Rect(header['bbox']))
        legend = doc[ref['position_evidence']['page']-1].get_text('text')
        if any(normalized(fragment) not in normalized(content) for fragment, content in ((item['code'], body), (item['text'], body), (header['excerpt'], heading), (ref['position_evidence']['excerpt'], legend))): raise ValueError('PDF text mismatch')
        rebuilt = copy.deepcopy(item)
        rebuilt['positions'] = copy.deepcopy(change['after_positions'])
        rebuilt['review_events'] = copy.deepcopy(item['review_events']) + [change['review_event']]
        if sha(canonical(rebuilt)) != change['postimage_sha256']: raise ValueError('postimage mismatch')
        strata[(after['component'], after['age_group'])] += 1
    if len(seen) != 71: raise ValueError('unexpected count')
    return {'version':'independent-pe-ei-position-review-v1', 'publication':manifest['id'], 'pins':{k:v[1] for k,v in PINS.items()}, 'review_script_sha256':sha(Path(__file__).read_bytes()), 'reviewed':len(seen), 'strata':[{'component':k[0], 'age_group':k[1], 'count':v} for k,v in sorted(strata.items())], 'method':'independent code: hashes and pre/post reconstruction; source PDF text clips, heading and printed age legend', 'limitations':['Automated text review uses source sidecar bboxes; no visual inspection or omission detection outside them.', 'Two item shards only; no global hierarchy, relation, provenance, currency, successor or product acceptance proof.', 'Proposals and review events remain pending; no source or publication modified.']}

if __name__ == '__main__':
    result = review()
    target = HERE/'independent-position-delta-review-20261105.json'
    with target.open('x') as out: json.dump(result, out, ensure_ascii=False, indent=2); out.write('\n')
    print(json.dumps({'path':str(target.relative_to(ROOT)), 'sha256':sha(target.read_bytes()), 'reviewed':result['reviewed'], 'strata':len(result['strata'])}))
