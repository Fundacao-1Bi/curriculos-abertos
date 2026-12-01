#!/usr/bin/env python3
"""Read pinned relation shards once; produce small MT reference collision audit."""
import gzip, hashlib, json, sys
from collections import Counter
from pathlib import Path
from prepare_six_item_delta import ROOT, MANIFEST, BASE_SHA, SOURCE, read_part

HERE=Path(__file__).resolve().parent
INVENTORY_SHA='b7fd01201841632e19b4fceb17c58dd385d637290ebb05cd2ca7dd5a8533e69f'
DRAFT_SHA='732aa5d2c086f754aec10a4d62a9cb9053cf8042c105b4992b4093165483cc66'
def digest(b): return hashlib.sha256(b).hexdigest()
def audit():
    mb=MANIFEST.read_bytes(); ib=(HERE/'global-reference-inventory-20261105.json').read_bytes(); db=(HERE/'page43-six-items-draft-v2.json').read_bytes()
    if (digest(mb),digest(ib),digest(db))!=(BASE_SHA,INVENTORY_SHA,DRAFT_SHA): raise ValueError('pin mismatch')
    m=json.loads(mb);inv=json.loads(ib);draft=json.loads(db)
    part=next(p for p in m['parts'] if p['kind']=='items' and p['path'].endswith('items-00031.jsonl.gz'))
    local=[x for x in read_part(part) if x.get('source_id')==SOURCE]; local_ids={x['id'] for x in local}
    if len(local)!=163 or len(local_ids)!=163:raise ValueError('local inventory mismatch')
    target_ids={f'ca:br-bncc-2018:{c}' for c in ('EI02TS01','EI02TS02','EI02TS03','EI03TS01','EI03TS02','EI03TS03')}
    planned={r['id'] for r in draft['national_references']}; previous={r['id'] for r in inv['relations_touching_national_items']}
    parts=[p for p in m['parts'] if p['kind']=='relations']; results=[]; actual=set(); all_ids=set(); counts=Counter(); hits=[]; scoped=[]
    for p in parts:
        path=(ROOT/p['path']).resolve(strict=True)
        if not path.is_relative_to((ROOT/'data/bundles').resolve()):raise ValueError('outside root')
        compressed=hashlib.sha256(); n=0
        with path.open('rb') as f:
            while chunk:=f.read(1024*1024):compressed.update(chunk);n+=len(chunk)
        if compressed.hexdigest()!=p['sha256'] or n!=p['bytes']:raise ValueError('compressed mismatch')
        decoded=hashlib.sha256();size=0;lines=0
        with gzip.open(path,'rb') as f:
            for line in f:
                decoded.update(line);size+=len(line);lines+=1;row=json.loads(line);rid=row['id'];all_ids.add(rid)
                if rid in planned:raise ValueError('planned relation collides')
                members=row.get('members',[]);national=[x for x in members if x.get('item_id') in target_ids]
                local_member=any(x.get('item_id') in local_ids for x in members)
                local_evidence=any(x.get('source_id')==SOURCE for x in row.get('evidence',[]))
                if local_member or local_evidence:
                    scoped.append({'id':rid,'members':members,'rule_id':row.get('rule_id'),'origin':row.get('origin'),'type':row.get('type'),'local_member':local_member,'local_evidence':local_evidence})
                if national:
                    actual.add(rid);local_members=[x for x in members if x.get('item_id') in local_ids]
                    if local_members:hits.append({'id':rid,'members':members,'rule_id':row.get('rule_id'),'origin':row.get('origin'),'type':row.get('type')})
                    counts['relations_with_local_source_members']+=bool(local_members)
                    counts['relations_with_non_target_members']+=any(x.get('item_id') not in local_ids|target_ids for x in members)
        if (decoded.hexdigest(),size,lines)!=(p['decoded_sha256'],p['decoded_bytes'],p['records']):raise ValueError('decoded mismatch')
        results.append({'path':p['path'],'sha256':p['sha256'],'decoded_sha256':p['decoded_sha256'],'records':lines})
    if len(parts)!=12 or len(actual)!=416 or actual!=previous:raise ValueError('national relation inventory mismatch')
    return {'schema':'mt-ei-relation-scope-audit/2','base_manifest_sha256':BASE_SHA,'draft_sha256':DRAFT_SHA,'inventory_sha256':INVENTORY_SHA,'parts':results,'local_count':len(local),'local_kinds':dict(Counter(x['kind'] for x in local)),'local_non_null_parents':sum(x.get('parent_id') is not None for x in local),'relations_examined':sum(x['records'] for x in results),'national_relations':len(actual),'counts':dict(counts),'national_relations_with_mt_members':hits,'all_relations_with_mt_member_or_evidence':scoped,'limitations':['Não compara sucessor ou alterações de relações em runtime.','A ausência de parent_id não demonstra hierarquia documental completa.','Não examina metadados ou outros bundles, bancos e exports.']}
if __name__=='__main__':print(json.dumps(audit(),sort_keys=True,ensure_ascii=False,indent=2))
