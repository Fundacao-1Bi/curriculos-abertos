#!/usr/bin/env python3
"""Bind previously inventoried AC EI specific learnings to the fixed ECA.

Read-only apart from an exclusive small report; never writes the bundle.
This is not whole-source reconciliation or progressive acceptance.
"""
import collections
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[4]
MANIFEST = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
ANCHORS = 'docs/evidence/source-audit-ac/anchors.json'
ADAPTER = 'data/manifests/uncoded/ac-source-items.json'
PDF = 'data/raw/AC/ac-cru-ei-ef.pdf'
OUTPUT = 'docs/evidence/source-audit-ac/progressive-ei-20261105/specific-binding-v3.json'
PINS = {MANIFEST:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
        ANCHORS:'db1ec009dcb25160af27e5a2b1cf2ceaac34367384f41cdd24ec987b9eac16d3',
        ADAPTER:'9cf5f61a74daab299ca3cf44e318d5e643f1dcb5af312e654c2d511b1475f543',
        PDF:'cbcd7249582d043ad893416c3c2fc0c8cb5056aee6f0e89eceb212aed680bf33'}
SOURCE = 'ac-cru-ei-ef'

def sha(b): return hashlib.sha256(b).hexdigest()
def norm(s): return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', s)).strip()
def require(ok, message):
    if not ok: raise ValueError(message)

def build():
    blobs = {p:(ROOT/p).read_bytes() for p in PINS}
    for path, expected in PINS.items(): require(sha(blobs[path]) == expected, f'changed input: {path}')
    manifest = json.loads(blobs[MANIFEST]); source = next(s for s in manifest['sources'] if s['id']==SOURCE)
    require(source['sha256']==PINS[PDF] and source['local_path']==PDF, 'source identity mismatch')
    require(manifest['id']=='ca-update-eca79f490623fc39addc954989d5e83f', 'publication mismatch')
    anchor_rows = [a for a in json.loads(blobs[ANCHORS]) if a.get('category') in ('ei-specific','ei-specific-unmarked')]
    adapter_rows = [a for a in json.loads(blobs[ADAPTER])['items'] if a.get('kind')=='aprendizagem_especifica']
    require(len(anchor_rows)==len(adapter_rows)==548, 'unexpected denominator')
    by_anchor = collections.defaultdict(list)
    for row in adapter_rows:
        pos=row['positions'][0]; first=row['evidence'][0]
        by_anchor[(row['page'],round(first['bbox'][1],1),pos['component'],pos['age_group'])].append(row)
    matches=[]
    for a in anchor_rows:
        rows=by_anchor[(a['page'],round(a['bbox'][1],1),a['component'],a['age_group'])]
        require(len(rows)==1 and norm(a['anchor_text']) in norm(rows[0]['raw_text']), 'anchor mismatch/ambiguity')
        matches.append(rows[0])
    require(len({r['locator'] for r in matches})==548, 'duplicate anchor binding')
    parts=[]; records=[]
    for suffix in ('00001','00002'):
        part=next(p for p in manifest['parts'] if p['kind']=='items' and p['path'].endswith('items-'+suffix+'.jsonl.gz'))
        packed=(ROOT/part['path']).read_bytes(); raw=gzip.decompress(packed); lines=raw.splitlines()
        require(len(packed)==part['bytes'] and sha(packed)==part['sha256'] and len(raw)==part['decoded_bytes'] and sha(raw)==part['decoded_sha256'] and len(lines)==part['records'], 'shard integrity mismatch')
        parts.append({'path':part['path'],'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256'],'records':len(lines)})
        records.extend(json.loads(line) for line in lines)
    candidate=[r for r in records if r.get('source_id')==SOURCE and r.get('kind')=='aprendizagem_especifica']
    index=collections.defaultdict(list)
    for row in candidate:
        for e in row['evidence']: index[e.get('locator')].append(row)
    bound=[]
    for a in matches:
        rows=index[a['locator']]; require(len(rows)==1,'candidate missing or ambiguous locator')
        r=rows[0]
        require(r['uf']=='AC' and r['text']==a['text'] and r['code']==a['code'] and r['positions']==a['positions'], 'candidate text/code/position mismatch')
        require(all(e['source_id']==SOURCE for e in r['evidence']) and
                [e['page'] for e in r['evidence']]==[e['page'] for e in a['evidence']], 'candidate evidence mismatch')
        bound.append((a,r))
    require(len(candidate)==548 and len({r['id'] for _,r in bound})==548, 'candidate set mismatch')
    coded_adapter=[a for a in json.loads(blobs[ADAPTER])['items'] if a.get('kind')=='objetivo_aprendizagem']
    coded_candidate=[r for r in records if r.get('source_id')==SOURCE and r.get('kind')=='objetivo_aprendizagem']
    require(len(coded_adapter)==len(coded_candidate)==93,'coded objective count differs')
    coded_index=collections.defaultdict(list)
    for row in coded_candidate:
        for e in row['evidence']: coded_index[e.get('locator')].append(row)
    coded=[]
    for a in coded_adapter:
        rows=coded_index[a['locator']];require(len(rows)==1,'coded candidate missing or ambiguous')
        r=rows[0]
        require(r['uf']=='AC' and r['text']==a['text'] and r['code']==a['code'] and r['positions']==a['positions'], 'coded candidate mismatch')
        require([e['page'] for e in r['evidence']]==[e['page'] for e in a['evidence']], 'coded evidence pages mismatch')
        coded.append(r)
    require(len({r['id'] for r in coded})==93,'coded objective duplicate')
    coded_by_id={r['id']:r for r in coded}
    for _,r in bound:
        parent=coded_by_id.get(r.get('parent_id'))
        require(parent is not None and parent['positions']==r['positions'] and
                r.get('source_context',{}).get('parent_code_original')==parent['code'],
                'specific learning parent/position mismatch')
    strata=collections.defaultdict(list)
    for a,r in bound:
        p=r['positions'][0];strata[(p['component'],p['age_group'])].append(r)
    require(len(strata)==15, 'expected five fields and three ages')
    samples=[]
    with fitz.open(stream=blobs[PDF],filetype='pdf') as pdf:
        for (field,age),items in sorted(strata.items()):
            r=min(items,key=lambda x:x['id']); checks=[]
            for e in r['evidence']:
                clip=pdf[e['page']-1].get_text('text',clip=fitz.Rect(e['bbox'])+(-1,-1,1,1))
                require(norm(e['excerpt']) in norm(clip),f'sample clip mismatch: {r["id"]}')
                checks.append({'page':e['page'],'bbox':e['bbox'],'excerpt_sha256':sha(e['excerpt'].encode()),'method':'native_pdf_clip_nfkc_whitespace_1pt_margin'})
            samples.append({'item_id':r['id'],'code':r['code'],'text_sha256':sha(r['text'].encode()),'position':r['positions'][0],
                            'source_id':SOURCE,'artifact_sha256':PINS[PDF],'evidence':checks,'status':'draft_not_accepted'})
    return {'kind':'ac-ei-specific-source-binding-draft/1','publication':manifest['id'],'pins':PINS,'shards':parts,
            'denominator':{'unit':'one printed specific learning start','prior_automated_inventory_independent_of_sidecar':True,'anchors':len(anchor_rows),'mapped_items':len(bound),
                           'coded_parent_objectives_bound':len(coded),'specific_parent_links_checked':len(bound),
                           'coded_parent_document_review':'historical inventory; samples not independently rechecked here'},
            'strata':[{'component':c,'age_group':a,'count':len(rows)} for (c,a),rows in sorted(strata.items())],
            'samples':samples,'limitations':['Anchors bind starts, not independent full-text transcriptions.',
              'Only two shards examined; no global uniqueness or relation preservation proof.',
              'PDF checks use native text, NFKC and whitespace normalization; not byte-literal or visual review.',
              'Positions, coded parent objectives and scope census require independent review; samples are drafts.',
              'No receipt, successor, SourceWhole or state acceptance.']}

if __name__=='__main__':
    report=build(); payload=(json.dumps(report,ensure_ascii=False,indent=2,sort_keys=True)+'\n').encode()
    with (ROOT/OUTPUT).open('xb') as out: out.write(payload)
    print(json.dumps({'output':OUTPUT,'sha256':sha(payload),'samples':len(report['samples'])},ensure_ascii=False))
