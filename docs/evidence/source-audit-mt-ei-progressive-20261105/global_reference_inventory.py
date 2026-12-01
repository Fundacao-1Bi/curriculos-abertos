#!/usr/bin/env python3
"""One streaming, read-only inventory; no bundle or database mutation."""
import gzip, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
MANIFEST = ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
MANIFEST_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
DRAFT_SHA = '879cd06f6a28d12e38eb8cafcc471fc6a6a77bda19bddfdf87496fc3f2ab9918'

def digest(data): return hashlib.sha256(data).hexdigest()
def strings(obj):
    if isinstance(obj,dict):
        for key,value in obj.items():
            yield key
            yield from strings(value)
    elif isinstance(obj,list):
        for value in obj: yield from strings(value)
    elif isinstance(obj,str): yield obj

def run():
    mb=MANIFEST.read_bytes(); db=(HERE/'page43-six-items-draft.json').read_bytes()
    if digest(mb)!=MANIFEST_SHA or digest(db)!=DRAFT_SHA: raise ValueError('input hash mismatch')
    manifest=json.loads(mb);draft=json.loads(db)
    ids={i['id'] for i in draft['additions']}; links=draft['proposed_national_references']
    if len(ids)!=6 or len(links)!=6:raise ValueError('target scope mismatch')
    relids={'ca:relation:'+digest('|'.join((draft['source_id'],'literal-national-code',r['target_item_id'],'referencia_nacional')).encode())[:24] for r in links}
    target_ids={r['target_item_id'] for r in links}; hits=[]; related=[]; parts=[]
    for part in manifest['parts']:
        if part['kind'] not in ('items','relations'): continue
        path=(ROOT/part['path']).resolve(strict=True)
        if not path.is_relative_to((ROOT/'data/bundles').resolve()):raise ValueError('part escaped bundle')
        rawhash=hashlib.sha256();size=0
        with path.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1048576),b''):rawhash.update(chunk);size+=len(chunk)
        if rawhash.hexdigest()!=part['sha256'] or size!=part['bytes']:raise ValueError('compressed part mismatch')
        decoded=hashlib.sha256();nbytes=0;count=0
        with gzip.open(path,'rb') as stream:
            for line in stream:
                decoded.update(line);nbytes+=len(line);count+=1;obj=json.loads(line)
                for value in set(strings(obj)) & (ids|relids): hits.append({'kind':part['kind'],'record_id':obj.get('id'),'matched':value})
                if part['kind']=='relations' and any(m.get('item_id') in target_ids for m in obj.get('members',[]) if isinstance(m,dict)):
                    related.append({'id':obj.get('id'),'members':[m for m in obj.get('members',[]) if m.get('item_id') in target_ids], 'type':obj.get('relation_type'),'origin':obj.get('origin')})
        if (decoded.hexdigest(),nbytes,count)!=(part['decoded_sha256'],part['decoded_bytes'],part['records']):raise ValueError('decoded part mismatch')
        parts.append({'kind':part['kind'],'path':part['path'],'records':count,'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256']})
    return {'schema':'mt-ei-global-reference-inventory/1','manifest_sha256':MANIFEST_SHA,'draft_sha256':DRAFT_SHA,'item_ids':sorted(ids),'proposed_relation_ids':sorted(relids),'hits':hits,'relations_touching_national_items':related,'parts':parts,'scope':'exact JSON keys and string values, items/relations only; not DB, metadata, other bundles, or semantic duplication'}

if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,sort_keys=True,indent=2))
