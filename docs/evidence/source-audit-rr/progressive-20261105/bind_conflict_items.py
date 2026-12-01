#!/usr/bin/env python3
"""Pin three RR conflict occurrences to ECA records and PDF geometry; no mutation."""
import gzip, hashlib, json
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF = ROOT / 'data/raw/RR/rr-dcr-ei-ef.pdf'
OUTPUT = HERE / 'rr-conflict-eca-bindings-20261105.json'
IDS = {
    'ca:rr-dcr-ei-ef:section:objective-p45-t0-r5': (45, 'EI01ET01', 'EI01ET01'),
    'ca:rr-dcr-ei-ef:section:objective-p78-t0-r5': (78, 'EI01ET01', 'EI03CG01'),
    'ca:rr-dcr-ei-ef:section:objective-p95-t0-r0': (95, 'E103ET04', 'EI03ET04'),
}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def main():
    mb = MANIFEST.read_bytes()
    require(digest(mb) == 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952', 'manifest changed')
    require(digest(PDF.read_bytes()) == 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112', 'PDF changed')
    manifest = json.loads(mb)
    parts = [p for p in manifest['parts'] if p['kind'] == 'items' and Path(p['path']).name in ('items-00050.jsonl.gz','items-00051.jsonl.gz')]
    require(len(parts) == 2 and len({Path(p['path']).name for p in parts}) == 2, 'parts differ')
    found = {}
    for part in parts:
        path = (ROOT / part['path']).resolve()
        require(path.is_relative_to(ROOT / 'data/bundles'), 'path escaped')
        raw = path.read_bytes()
        require(len(raw) == part['bytes'] and digest(raw) == part['sha256'], 'compressed mismatch')
        h = hashlib.sha256(); count = size = 0
        with gzip.open(path, 'rb') as stream:
            for line in stream:
                h.update(line); count += 1; size += len(line)
                row = json.loads(line)
                if row.get('id') in IDS:
                    require(row['id'] not in found and row.get('source_id') == 'rr-dcr-ei-ef', 'ID/source collision')
                    found[row['id']] = row
        require(count == part['records'] and size == part['decoded_bytes'] and h.hexdigest() == part['decoded_sha256'], 'decoded mismatch')
    require(set(found) == set(IDS), 'missing item')
    result = []
    for item_id, (page, code, candidate) in IDS.items():
        row = found[item_id]
        require(row['code'] == code and len(row['evidence']) == 1 and row['evidence'][0]['page'] == page, 'literal binding mismatch')
        require(row['text'] == row['evidence'][0]['excerpt'], 'text/excerpt mismatch')
        result.append({'id': item_id, 'page_physical': page, 'literal_code': code, 'candidate_bncc_code': candidate,
                       'item_sha256': digest(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()),
                       'text_sha256': digest(row['text'].encode()), 'evidence_bbox': row['evidence'][0]['bbox'],
                       'relation_status': 'candidate_only_no_relation_created'})
    # Keep both text spans as individual evidence, including the visually
    # detached point; geometry alone cannot decide its editorial membership.
    page = fitz.open(PDF)[94]
    lines = []
    for block in page.get_text('dict', clip=fitz.Rect(169, 85, 262, 389))['blocks']:
        for line in block.get('lines', []):
            text = ''.join(span['text'] for span in line['spans']).strip()
            if text:
                lines.append({'text': text, 'bbox': [round(x, 4) for x in line['bbox']]})
    require(lines[-2]['text'] == 'suportes.' and lines[-1]['text'] == '.', 'unexpected final glyphs')
    require(lines[-1]['bbox'][1] > lines[-2]['bbox'][3], 'glyph separation not demonstrated')
    output = {'status':'conflict_binding_not_delta_or_approval', 'base_publication':manifest['id'], 'manifest_sha256':digest(mb),
              'rr_pdf_sha256':digest(PDF.read_bytes()), 'items':result,
              'page95_final_lines':lines[-2:], 'page95_detached_point_status':'editorial_membership_unresolved',
              'limits':['Only two item shards examined; no global collision or relation inventory.',
                        'PDF glyph geometry does not establish editorial intent or authorize deleting the detached point.',
                        'National references are candidates; no relations or publication changes.']}
    payload = (json.dumps(output, ensure_ascii=False, indent=2) + '\n').encode()
    if OUTPUT.exists():
        require(OUTPUT.read_bytes() == payload, 'existing report differs')
    else:
        with OUTPUT.open('xb') as f: f.write(payload)
    print(str(OUTPUT.relative_to(ROOT)), digest(payload))

if __name__ == '__main__': main()
