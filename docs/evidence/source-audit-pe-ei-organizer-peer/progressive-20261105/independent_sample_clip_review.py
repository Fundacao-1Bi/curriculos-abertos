"""Read-only verification of 14 PE EI draft clips; no sample is approved."""
import hashlib
import json
import pathlib
import re
import unicodedata
import fitz

ROOT = pathlib.Path(__file__).resolve().parents[4]
HERE = pathlib.Path(__file__).resolve().parent
INPUTS = {
    'pdf': (ROOT/'data/raw/PE/pe-curriculo-ei.pdf', 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
    'census': (HERE.parent/'primary-census.json', 'f7dd4d6d796172f36f808b717304a5064fea203b7f9aac9b350630739808ff00'),
    'binding': (HERE/'post-delta-sample-binding.json', 'e9b94d6760209d4d510d845f9d20d171cd28d9c417d5f7ced3b128033f450a89'),
    'sidecar': (ROOT/'data/manifests/uncoded/pe-ei-objectives-items.json', '3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5'),
}
OUTPUT = HERE/'independent-sample-clip-review-20261105.json'
def digest(b): return hashlib.sha256(b).hexdigest()
def norm(x): return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', x)).strip()
def main():
    raw = {k: p.read_bytes() for k,(p,_) in INPUTS.items()}
    if any(digest(raw[k]) != expected for k,(_,expected) in INPUTS.items()): raise ValueError('Input identity changed')
    cells = {c['code']:c for c in json.loads(raw['census'])['cells']}
    sidecar = {c['code']:c for c in json.loads(raw['sidecar']) if c.get('kind')=='objetivo_aprendizagem'}
    samples = json.loads(raw['binding'])['samples']
    if len(samples)!=14 or len({s['code'] for s in samples})!=14: raise ValueError('Unexpected sample set')
    pdf = fitz.open(INPUTS['pdf'][0]); results=[]
    for sample in samples:
        code=sample['code']; cell=cells[code]; item=sidecar[code]
        discrepancies=[]
        for line in cell['body_lines']:
            observed=norm(pdf[line['page']-1].get_textbox(fitz.Rect(line['bbox'])))
            if observed!=norm(line['text']): discrepancies.append({'page':line['page'],'bbox':line['bbox'],'expected':line['text'],'observed':observed})
        id_text=norm(pdf[cell['identifier']['page']-1].get_textbox(fitz.Rect(cell['identifier']['bbox'])))
        id_ok=norm(cell['code_original']) in id_text
        text_match=norm(cell['text'])==norm(item['text'])
        sidecar_hash=digest(item['text'].encode('utf-8'))
        results.append({'code':code,'item_id':sample['item_id'],'page':cell['page'],
            'identifier_clip_matches':id_ok,'body_line_count':len(cell['body_lines']),
            'body_line_mismatches':discrepancies,'sidecar_text_matches_census_after_whitespace_normalization':text_match,
            'sidecar_exact_text_sha256':sidecar_hash,'draft_text_hash_matches_sidecar':sidecar_hash==sample['text_sha256'],
            'census_exact_text_sha256':digest(cell['text'].encode('utf-8'))})
    report={'status':'automated_clip_review_not_acceptance','source_id':'pe-curriculo-ei',
      'inputs_sha256':{k:digest(v) for k,v in raw.items()},'samples':results,
      'limitations':['Uses prior cell bboxes; cannot establish completeness or detect omitted text outside those boxes.',
        'Whitespace normalization permits differences such as multiple spaces; exact hashes remain recorded.',
        'Does not visually inspect layout, verify age/field, candidate postimage, official chain or currency.',
        'Samples describe a virtual position delta, not accepted samples or an integrated candidate.']}
    with OUTPUT.open('x') as f: json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'sha256':digest(OUTPUT.read_bytes()),'samples':len(results),
        'bad_identifiers':sum(not r['identifier_clip_matches'] for r in results),
        'body_line_mismatches':sum(len(r['body_line_mismatches']) for r in results),
        'sidecar_normalized_mismatches':sum(not r['sidecar_text_matches_census_after_whitespace_normalization'] for r in results),
        'sample_hash_mismatches':sum(not r['draft_text_hash_matches_sidecar'] for r in results)}))
if __name__=='__main__':main()
