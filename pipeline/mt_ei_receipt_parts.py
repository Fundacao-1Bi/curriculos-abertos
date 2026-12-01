"""Pure construction core for a future admitted MT EI RAW receipt.

This module intentionally has no CLI or filesystem/database access.  It cannot
authenticate its arguments or emit a receipt.  The future QaExecutor admission
must independently read and authenticate all shards, BR context, source, schema,
code and documentary evidence before calling it, then validate the artifact.
"""
from __future__ import annotations
from copy import deepcopy
import hashlib,json

SOURCE='mt-drc-ei-primario-2018'
NATIONAL='br-bncc-2018'
EXPECTED_CODES=frozenset(f'EI{age}TS0{n}' for age in ('02','03') for n in (1,2,3))

def _base_digest(local,relations,national):
    payload={k:sorted(rows,key=lambda x:x['id']) for k,rows in [('local',local),('relations',relations),('national',national)]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def _delta_digest(additions,relations):
    payload={k:sorted(rows,key=lambda x:x['id']) for k,rows in [('additions',additions),('relations',relations)]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def assemble(base_local, base_local_relations, national_context, additions, added_relations, *, expected_local_ids, expected_relation_ids, expected_national_ids, expected_national_sources, expected_base_payload_sha256, expected_delta_payload_sha256):
    """Return isolated payload parts, refusing incomplete or colliding inventories.

    The expected ID inventories must originate from the same verified immutable
    base. They are NOT independently authenticated by this function.
    """
    def unique(rows,expected,label):
        if not isinstance(rows,list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) for x in rows):raise ValueError(label+' invalid')
        ids=[x['id'] for x in rows]
        if len(ids)!=len(set(ids)) or set(ids)!=set(expected) or len(expected)!=len(set(expected)):raise ValueError(label+' inventory mismatch')
        return set(ids)
    local=unique(base_local,expected_local_ids,'local')
    old_rel=unique(base_local_relations,expected_relation_ids,'relations')
    national=unique(national_context,expected_national_ids,'national')
    sources=set(expected_national_sources)
    if len(local)!=163 or len(old_rel)!=87 or not national or not sources or len(sources)!=len(expected_national_sources) or NATIONAL not in sources:raise ValueError('base counts mismatch')
    if any(x.get('source_id')!=SOURCE or x.get('uf')!='MT' for x in base_local) or any(x.get('source_id') not in sources or x.get('uf')!='BR' for x in national_context):raise ValueError('source mismatch')
    if _base_digest(base_local,base_local_relations,national_context)!=expected_base_payload_sha256:raise ValueError('base payload mismatch')
    new=unique(additions,[x.get('id') for x in additions],'additions'); new_rel=unique(added_relations,[x.get('id') for x in added_relations],'new relations')
    if len(new)!=6 or len(new_rel)!=6 or local & new or national & (local|new) or old_rel & new_rel:raise ValueError('addition count or collision')
    if any(x.get('source_id')!=SOURCE or x.get('uf')!='MT' for x in additions) or {x.get('code') for x in additions}!=EXPECTED_CODES:raise ValueError('addition source or code mismatch')
    if _delta_digest(additions,added_relations)!=expected_delta_payload_sha256:raise ValueError('delta payload mismatch')
    local_by_id={x['id']:x for x in base_local+additions}; national_by_id={x['id']:x for x in national_context}
    def check_relations(rows, allowed_local, *, new_rows=False):
        seen=set()
        for r in rows:
            members=r.get('members');
            if not isinstance(members,list) or len(members)!=2:raise ValueError('unexpected relation members')
            src=[m.get('item_id') for m in members if isinstance(m,dict) and m.get('role')=='source']
            dst=[m.get('item_id') for m in members if isinstance(m,dict) and m.get('role')=='target']
            if r.get('rule_id')!='literal-national-code' or len(src)!=1 or len(dst)!=1 or src[0] not in allowed_local or dst[0] not in national or src[0] in seen:raise ValueError('relation scope mismatch')
            source=local_by_id[src[0]]; target=national_by_id[dst[0]]; code=source.get('code')
            if not isinstance(code,str) or not code or target.get('source_id')!=NATIONAL or target.get('code')!=code or target.get('id')!=f'ca:br-bncc-2018:{code}':raise ValueError('literal national identity mismatch')
            if not isinstance(r.get('evidence'),list) or not any(isinstance(e,dict) and e.get('source_id')==SOURCE for e in r['evidence']):raise ValueError('relation evidence missing')
            if new_rows:
                if not isinstance(source.get('text'),str) or not source['text'] or source['text']!=target.get('text'):raise ValueError('proposed national text differs')
                evidence=source.get('evidence')
                if not isinstance(evidence,list) or len(evidence)!=1 or not isinstance(evidence[0],dict) or evidence[0].get('source_id')!=SOURCE or evidence[0].get('page')!=43 or r['evidence']!=evidence:raise ValueError('proposed documentary evidence differs')
                if r.get('relation_type')!='referencia_nacional' or r.get('origin')!='declaracao_fonte' or r.get('technical_validation_status')!='literal_code_checked' or r.get('publication_status')!='documented_reference' or r.get('pedagogical_review_status')!='not_reviewed':raise ValueError('proposed relation status differs')
                expected_scope='Literal national-code reference only; equivalence, coverage union and prerequisite not asserted.'
                if r.get('scope')!=expected_scope or next(m for m in members if m['role']=='source').get('scope')!=expected_scope or next(m for m in members if m['role']=='target').get('scope')!='national reference item':raise ValueError('proposed relation scope differs')
            seen.add(src[0])
        return seen
    check_relations(base_local_relations,local)
    if check_relations(added_relations,new,new_rows=True)!=new:raise ValueError('missing proposed relation')
    return {'items':deepcopy(base_local+additions+national_context),'relations':deepcopy(base_local_relations+added_relations), 'context_source_ids':sorted(sources), 'target_source_ids':[SOURCE]}
