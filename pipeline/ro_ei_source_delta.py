"""Prepare RO EI adapter changes without modifying the adapter or a bundle.

Only the confirmed page-74 footer and the page-65 missing learning are included.
Age assignments whose printed code conflicts with the heading remain untouched.
"""
from __future__ import annotations
import copy, hashlib, json

SOURCE='ro-rcro-ei'
NEW_KEY='manual-p65-ei02o07-3'
NEW_ID=f'ca:{SOURCE}:section:{NEW_KEY}'
FOOTER_KEY='code-p74-17-1'

def canonical(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def prepare(adapter, footer_proposal, missing_proposal, collision_report):
    """Build a guarded, reversible patch in memory; raises on changed inputs."""
    if adapter.get('source_id') != SOURCE or footer_proposal.get('source_id') != SOURCE or missing_proposal.get('source_id') != SOURCE:
        raise ValueError('source mismatch')
    if not (adapter.get('artifact_sha256') == footer_proposal.get('source_sha256') == missing_proposal.get('source_sha256')):
        raise ValueError('source artifact mismatch')
    if (collision_report.get('status') != 'clear' or collision_report.get('proposed_id') != NEW_ID
        or collision_report.get('printed_code') != 'RO.EI02O07.3' or collision_report.get('id_collisions') != []
        or collision_report.get('same_source_exact_code_matches') != []):
        raise ValueError('collision scan not clear')
    items=adapter['items']; keys=[x['key'] for x in items]
    if len(keys)!=len(set(keys)) or NEW_KEY in keys: raise ValueError('duplicate item key')
    if any(x.get('code')=='RO.EI02O07.3' for x in items): raise ValueError('printed code already structured')
    bykey={x['key']:x for x in items}
    changes=[x for x in footer_proposal['changes'] if x['key']==FOOTER_KEY]
    if len(changes)!=1: raise ValueError('footer proposal missing')
    change=changes[0]; old=bykey[FOOTER_KEY]; corrected=copy.deepcopy(change['after'])
    if canonical(old)!=change['before_sha256'] or canonical(corrected)!=change['after_sha256']:
        raise ValueError('footer preimage mismatch')
    expected=copy.deepcopy(old)
    if not old['text'].endswith(' \n77') or old['evidence'][0]['excerpt']!=old['text']:
        raise ValueError('unexpected footer')
    expected['text']=old['text'][:-4]; expected['evidence'][0]['excerpt']=expected['text']
    expected['evidence'][0]['bbox']=change['source_proof']['body_bbox']
    if expected!=corrected: raise ValueError('unapproved footer changes')
    new=copy.deepcopy(missing_proposal['proposed_item'])
    if (new['key']!=NEW_KEY or missing_proposal['proposed_item_id']!=NEW_ID
        or new['source_id']!=SOURCE or new['code']!='RO.EI02O07.3'
        or new['kind']!='objetivo_aprendizagem' or new['parent_key']!='campo-eo-idade-02'
        or new['text']!='Desenvolver a capacidade de trabalhar e conviver em grupo.'
        or new.get('page')!=65 or len(new.get('evidence',[]))!=2
        or any(e.get('page')!=65 or e.get('source_id')!=SOURCE for e in new['evidence'])
        or new['evidence'][0].get('bbox')!=missing_proposal['geometry']['text_bbox']
        or new['evidence'][1].get('bbox')!=missing_proposal['geometry']['code_bbox']
        or new['evidence'][0].get('excerpt')!=new['text']
        or new['evidence'][1].get('excerpt')!=new['code']
        or new['parent_key'] not in bykey): raise ValueError('unexpected new learning')
    context=bykey[missing_proposal['context_retained']['key']]
    if hashlib.sha256(context['text'].encode()).hexdigest()!=missing_proposal['context_retained']['text_sha256']:
        raise ValueError('context mismatch')
    if new['positions']!=bykey['code-p65-18-1']['positions']: raise ValueError('position mismatch')
    # Required by source_uncoded_items; the source order is deliberately omitted
    # until a source-wide ordering update can preserve existing stable numbers.
    new['locator']=f'ro-ei:{NEW_KEY}:body'
    new['actor_type']='automated';new['actor_id']='curriculos-abertos:ro-ei-geometry-review'
    new['extraction_method']='primary-pdf-glyph-geometry-with-independent-review-v1'
    new['technical_validation_status']='primary_code_and_text_in_physical_region_checked'
    new['source_context']['group_basis']='Printed age heading on p63 and line geometry before next heading on p65; automated and visual review; no inferred code correction.'
    return {'source_id':SOURCE,'artifact_sha256':adapter['artifact_sha256'],
        'operations':[{'op':'replace_item','key':FOOTER_KEY,'before_sha256':canonical(old),'after':corrected},
                      {'op':'add_item','key':NEW_KEY,'after':new}],
        'preserve':['contexto-pagina-65','all other source items and their fields','printed code verbatim'],
        'excluded':'19 age/parent changes with conflicting printed code versus physical heading remain unaltered',
        'limitations':['Source-level patch only; not a successor, receipt, SourceWhole reconciliation or national acceptance.',
                       'Run adapter ingestion, sample rebinding, hierarchy and full preservation verification before integration.']}


def apply_to_adapter(adapter, patch, *, expected_adapter_sha256, expected_patch_sha256):
    """Apply these two operations to a copy; callers must verify evidence pins.

    The original input remains untouched even on failure. Does not install the
    resulting adapter, alter a bundle, create a receipt, or validate hierarchy.
    """
    if canonical(adapter)!=expected_adapter_sha256 or canonical(patch)!=expected_patch_sha256:
        raise ValueError('full adapter or patch fingerprint mismatch')
    if adapter.get('source_id')!=SOURCE or patch.get('source_id')!=SOURCE or adapter.get('artifact_sha256')!=patch.get('artifact_sha256'):
        raise ValueError('patch source mismatch')
    operations=patch.get('operations')
    if not isinstance(operations,list) or len(operations)!=2:
        raise ValueError('unexpected operations')
    replace,add=operations
    if (replace.get('op'),replace.get('key'),add.get('op'),add.get('key')) != ('replace_item',FOOTER_KEY,'add_item',NEW_KEY):
        raise ValueError('unexpected operation order or keys')
    result=copy.deepcopy(adapter); items=result['items']; keys=[x['key'] for x in items]
    if len(keys)!=len(set(keys)) or NEW_KEY in keys or keys.count(FOOTER_KEY)!=1:
        raise ValueError('duplicate or missing key')
    index=keys.index(FOOTER_KEY); old=items[index]; new=copy.deepcopy(replace['after'])
    if canonical(old)!=replace.get('before_sha256') or new.get('key')!=FOOTER_KEY:
        raise ValueError('footer precondition mismatch')
    candidate=add.get('after',{})
    if candidate.get('key')!=NEW_KEY or any(x.get('code')=='RO.EI02O07.3' for x in items):
        raise ValueError('new item collision')
    if not old['text'].endswith(' \n77') or old['evidence'][0]['excerpt']!=old['text']:
        raise ValueError('unexpected footer text')
    expected=copy.deepcopy(old);expected['text']=old['text'][:-4];expected['evidence'][0]['excerpt']=expected['text']
    expected['evidence'][0]['bbox']=new['evidence'][0]['bbox']
    if expected!=new:raise ValueError('unapproved replacement fields')
    if (candidate.get('source_id')!=SOURCE or candidate.get('code')!='RO.EI02O07.3'
        or candidate.get('kind')!='objetivo_aprendizagem' or candidate.get('parent_key')!='campo-eo-idade-02'
        or candidate.get('text')!='Desenvolver a capacidade de trabalhar e conviver em grupo.'):
        raise ValueError('unapproved new learning')
    items[index]=new;items.append(copy.deepcopy(candidate))
    return result
