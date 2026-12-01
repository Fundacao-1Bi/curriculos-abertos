"""Inspect 44 source-side PE EI objectives missing from two pinned ECA shards.

Outputs a non-ingestible proposal only. The unit is one printed objective cell.
"""
import collections
import gzip
import hashlib
import json
import pathlib
import re
import unicodedata
import fitz

ROOT = pathlib.Path(__file__).resolve().parents[4]
HERE = pathlib.Path(__file__).resolve().parent
INPUTS = {
    'pdf': ('data/raw/PE/pe-curriculo-ei.pdf', 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
    'sidecar': ('data/manifests/uncoded/pe-ei-objectives-items.json', '3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5'),
    'census': ('docs/evidence/source-audit-pe-ei-organizer-peer/primary-census.json', 'f7dd4d6d796172f36f808b717304a5064fea203b7f9aac9b350630739808ff00'),
    'binding': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/eca-binding.json', '14a02cd9f755e851bf83068b1efdd3ac6689757a114a3158f98271d062e704d8'),
    'manifest': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json', 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
}
OUT = HERE/'missing-objective-clip-proposal-20261105.json'
def sha(b): return hashlib.sha256(b).hexdigest()
def norm(s): return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', s)).strip()
def main():
    raw = {name: (ROOT/path).read_bytes() for name,(path,_) in INPUTS.items()}
    if any(sha(raw[name]) != expected for name,(_,expected) in INPUTS.items()): raise ValueError('Input pin changed')
    census = {x['code']: x for x in json.loads(raw['census'])['cells']}
    sidecar = {x['key']: x for x in json.loads(raw['sidecar']) if x.get('kind') == 'objetivo_aprendizagem'}
    binding = json.loads(raw['binding']); manifest = json.loads(raw['manifest'])
    missing = [x for x in binding['objectives'] if not x['matching_code_ids']]
    if len(missing) != 44 or len(sidecar) != 115: raise ValueError('Unexpected scope')
    rows = []; parts = []
    for n in (36, 37):
        part = next(p for p in manifest['parts'] if p['kind']=='items' and p['path'].endswith(f'/items-{n:05}.jsonl.gz'))
        compressed = (ROOT/part['path']).read_bytes(); decoded = gzip.decompress(compressed)
        if (len(compressed), sha(compressed), len(decoded), sha(decoded)) != (part['bytes'], part['sha256'], part['decoded_bytes'], part['decoded_sha256']): raise ValueError('Shard identity changed')
        records = [json.loads(line) for line in decoded.splitlines()]
        if len(records) != part['records']: raise ValueError('Shard count changed')
        rows += [r for r in records if r.get('source_id') == 'pe-curriculo-ei']
        parts.append({'path':part['path'], 'sha256':part['sha256'], 'decoded_sha256':part['decoded_sha256'], 'records':len(records)})
    by_id = {r['id']:r for r in rows}; codes = collections.Counter(r.get('code') for r in rows if r.get('kind')=='objetivo_aprendizagem')
    if len(rows)!=187 or len(by_id)!=len(rows): raise ValueError('Unexpected source inventory')
    pdf = fitz.open(ROOT/INPUTS['pdf'][0]); proposed=[]
    for target in sorted(missing, key=lambda x:x['code']):
        record = sidecar[target['sidecar_key']]; cell = census[target['code']]
        if record['code']!=target['code'] or sha(record['text'].encode())!=target['text_sha256'] or norm(record['text'])!=norm(cell['text']): raise ValueError('Code or text binding failed')
        code = norm(pdf[cell['identifier']['page']-1].get_textbox(fitz.Rect(cell['identifier']['bbox'])))
        if norm(cell['code_original']) not in code: raise ValueError('Identifier clip mismatch: '+target['code'])
        failures=[]
        for line in cell['body_lines']:
            observed=norm(pdf[line['page']-1].get_textbox(fitz.Rect(line['bbox'])))
            if observed!=norm(line['text']): failures.append({'page':line['page'],'bbox':line['bbox'],'observed':observed,'expected':line['text']})
        item_id = record['expected_final_id']; parent_id='ca:pe-curriculo-ei:section:'+record['parent_key']; parent=by_id.get(parent_id)
        proposed.append({'code_original':record['code_original'], 'proposed_id':item_id, 'parent_id':parent_id,
           'page':record['page'], 'component':target['component'], 'age_group':target['age_group'],
           'text_sha256':target['text_sha256'], 'sidecar_key':record['key'],
           'identifier_clip_matches':True, 'body_line_count':len(cell['body_lines']), 'line_mismatches':failures,
           'proposed_id_exists_in_two_shards':item_id in by_id, 'code_exists_in_two_shards':codes[record['code']],
           'parent_exists_in_two_shards':parent is not None, 'parent_kind':parent.get('kind') if parent else None})
    desired=[x for x in proposed if x['component']=='Traços, sons, cores e formas' and x['age_group']=='Crianças bem pequenas (um ano e sete meses a três anos e onze meses)']
    if len(desired)!=7: raise ValueError('Unexpected missing stratum')
    sample=min(desired,key=lambda x:sha(x['proposed_id'].encode()))
    result={'status':'source_side_diagnostic_not_ingestible','publication':binding['publication'],
      'pins':{name:expected for name,(_,expected) in INPUTS.items()}, 'parts':parts,
      'objectives':proposed, 'missing_stratum_draft':sample['proposed_id'],
      'limitations':['Text review is automated, reuses prior bboxes, and cannot prove no omitted text.',
        'The proposed ID and parent are sidecar plans, not validated additions or accepted candidate items.',
        'Only two item shards were searched; no global ID, code, hierarchy, relations or other-publication proof.',
        'The 15th stratum sample is only a draft of an absent candidate item and cannot pass the beta gate.',
        'Official source chain, current applicability, independent census and visual review remain pending.']}
    with OUT.open('x') as f: json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'sha256':sha(OUT.read_bytes()),'objectives':len(proposed),'line_mismatches':sum(len(x['line_mismatches']) for x in proposed),
       'parents_present':sum(x['parent_exists_in_two_shards'] for x in proposed),'ids_existing':sum(x['proposed_id_exists_in_two_shards'] for x in proposed),
       'candidate_stratum_draft':sample['proposed_id']}))
if __name__=='__main__':main()
