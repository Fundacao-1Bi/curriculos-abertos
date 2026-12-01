#!/usr/bin/env python3
"""Validate a non-ingestible MT relation preservation plan from pinned reports."""
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
AUDIT_SHA='9a0e9a298211ead8e05f2504c87e92379253fee9990fbd34ef1201735936fa12'
DRAFT_SHA='732aa5d2c086f754aec10a4d62a9cb9053cf8042c105b4992b4093165483cc66'
def digest(b):return hashlib.sha256(b).hexdigest()
def validate(audit_bytes,draft_bytes):
    if digest(audit_bytes)!=AUDIT_SHA or digest(draft_bytes)!=DRAFT_SHA:raise ValueError('pinned report mismatch')
    a=json.loads(audit_bytes);d=json.loads(draft_bytes); old=a['all_relations_with_mt_member_or_evidence']; new=d['national_references']
    if len(old)!=87 or len(new)!=6 or a['local_count']!=163 or a['relations_examined']!=57423:raise ValueError('scope mismatch')
    old_ids={r['id'] for r in old}; new_ids={r['id'] for r in new}
    if len(old_ids)!=87 or len(new_ids)!=6 or old_ids & new_ids:raise ValueError('relation identity collision')
    mt='ca:mt-drc-ei-primario-2018:'; br='ca:br-bncc-2018:'
    for r in old:
        members=r['members']; pairs={(m['item_id'].startswith(mt),m['item_id'].startswith(br),m['role']) for m in members}
        if not r['local_member'] or not r['local_evidence'] or r['rule_id']!='literal-national-code' or len(members)!=2 or pairs!={(True,False,'source'),(False,True,'target')}:raise ValueError('unexpected existing membership')
    for r in new:
        members=r['members']; pairs={(m['item_id'].startswith(mt),m['item_id'].startswith(br),m['role']) for m in members}
        if r['rule_id']!='literal-national-code' or len(members)!=2 or pairs!={(True,False,'source'),(False,True,'target')}:raise ValueError('unexpected proposed membership')
    return {'schema':'mt-ei-relation-preservation-plan/1','status':'not_ingestible','audit_sha256':AUDIT_SHA,'draft_sha256':DRAFT_SHA,'existing_mt_items':163,'proposed_items':6,'existing_mt_scoped_relations':87,'proposed_relations':6,'existing_relation_ids':sorted(old_ids),'proposed_relation_ids':sorted(new_ids),'required_before_integration':['Recibo RAW deve preservar os 163 itens existentes e suas 87 relações MT com payload integral idêntico, além de incluir as seis adições e seis relações propostas.','Comparar o sucessor completo e os 416 agrupamentos que tocam os alvos nacionais; não presumir preservação por contagem.','Resolver hierarquia documental, procedência, amostras, cobertura, isolamento e gates.'],'limitations':['Relatório de escopo registra membros e atributos selecionados, não payload completo das 87 relações.','Não verifica banco, outros bundles, referências em metadados ou equivalência pedagógica.']}
if __name__=='__main__': print(json.dumps(validate((HERE/'relation-scope-audit-v2-20261105.json').read_bytes(),(HERE/'page43-six-items-draft-v2.json').read_bytes()),sort_keys=True,ensure_ascii=False,indent=2))
