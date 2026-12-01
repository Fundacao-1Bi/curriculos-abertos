"""Read-only inventory of PE proposal IDs in the pinned ECA; never writes a corpus."""
import gzip, hashlib, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[4]
HERE = pathlib.Path(__file__).resolve().parent
MANIFEST = ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
SIDECAR = ROOT/'data/manifests/uncoded/pe-ei-objectives-items.json'
PROPOSAL = HERE/'missing-objective-clip-proposal-20261105.json'
OUT = HERE/'global-target-inventory-20261105.json'
PINS = {'manifest':'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952','sidecar':'3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5','proposal':'45f4405aeccf1fc23ac119f19888d6dc904a59bc2870356ca56ded6ceef76028'}
def digest(b): return hashlib.sha256(b).hexdigest()
def visit(value, wanted, path='$'):
    if isinstance(value,dict):
        for k,v in value.items():
            if k in wanted: yield (k,path+'[key]')
            yield from visit(v,wanted,path+'.'+k)
    elif isinstance(value,list):
        for i,v in enumerate(value): yield from visit(v,wanted,f'{path}[{i}]')
    elif isinstance(value,str) and value in wanted: yield (value,path)
def main():
    files={'manifest':MANIFEST,'sidecar':SIDECAR,'proposal':PROPOSAL}
    raw={k:p.read_bytes() for k,p in files.items()}
    assert all(digest(raw[k])==v for k,v in PINS.items()),'input pin mismatch'
    manifest=json.loads(raw['manifest']); sidecar=json.loads(raw['sidecar']); proposal=json.loads(raw['proposal'])
    nodes={x['expected_final_id']:x for x in sidecar}; wanted={x['proposed_id'] for x in proposal['objectives']}
    assert len(wanted)==44
    frontier=set(wanted)
    while frontier:
        next_frontier=set()
        for item_id in frontier:
            node=nodes[item_id]; key=node.get('parent_key')
            if key:
                parent='ca:pe-curriculo-ei:section:'+key
                assert parent in nodes
                if parent not in wanted: wanted.add(parent);next_frontier.add(parent)
        frontier=next_frontier
    assert len(wanted)==60
    hits=[]; parts=[]; mt=[]
    mt_codes={f'EI{age}TS{n:02d}' for age in ('02','03') for n in range(1,4)}
    for part in manifest['parts']:
        if part['kind'] not in ('items','relations'): continue
        path=ROOT/part['path']; compressed=hashlib.sha256(); size=0
        with path.open('rb') as f:
            while b:=f.read(1024*1024): compressed.update(b);size+=len(b)
        assert (size,compressed.hexdigest())==(part['bytes'],part['sha256']),part['path']
        decoded=hashlib.sha256(); n=0; decoded_size=0
        with gzip.open(path,'rb') as f:
            for line in f:
                decoded.update(line);decoded_size+=len(line);n+=1; row=json.loads(line)
                for match,location in visit(row,wanted): hits.append({'id':match,'record_id':row.get('id'),'kind':part['kind'],'part':part['path'],'location':location})
                if part['kind']=='items' and row.get('source_id')=='mt-drc-ei-primario-2018' and row.get('code') in mt_codes:
                    mt.append({'code':row['code'],'id':row.get('id'),'part':part['path']})
        assert (n,decoded_size,decoded.hexdigest())==(part['records'],part['decoded_bytes'],part['decoded_sha256']),part['path']
        parts.append({'path':part['path'],'kind':part['kind'],'records':n,'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256']})
    result={'status':'read_only_diagnostic_not_delta','pins':PINS,'script_sha256':digest(pathlib.Path(__file__).read_bytes()),'wanted_ids':sorted(wanted),'hits':hits,'parts':parts,'mt_specific_codes':sorted(mt,key=lambda x:x['code']),'limitations':['Only exact strings and JSON object keys in item/relation records are searched.','Manifest metadata, databases, other bundles, exports and caches are not searched.','Presence of an ancestor alone does not prove correct hierarchy or source binding.']}
    with OUT.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
    print(json.dumps({'sha256':digest(OUT.read_bytes()),'parts':len(parts),'records':sum(x['records'] for x in parts),'hits':len(hits),'mt_specific_codes':len(mt)}))
if __name__=='__main__':main()
