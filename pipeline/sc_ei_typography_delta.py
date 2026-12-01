"""Bounded SC EI text correction proposal; no publication or receipt writes.

The source-level patch must remain a draft until the outstanding independent
visual checks and source/relation review have been completed. Callers must
separately authenticate the complete base collection and all proof artifacts.
"""
from __future__ import annotations
import copy
import hashlib
import json
import re
import unicodedata

SOURCE = 'sc-cb-eief-2019-atual'
BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PROPOSAL_SHA = 'c8151b405ef56371b7d068864050ed65f4ffd24296eafa225930d47625a95f32'
PENDING_ID = 'ca:sc-cb-eief-2019-atual:5645ca0eaa127efb11cd'
EVENT = {'actor_type':'automated','actor_id':'agent:sc-ei-typography-20261105',
         'method':'scoped_native_pdf_bbox_review','at':'2026-11-05T06:24:03Z',
         'result':'pending_documentary_review'}

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(value).hexdigest()

def normalize(text):
    """Search normalization identical to current ingestion's public contract."""
    text = re.sub(r'\u00ad\s*', '', re.sub(r'(?<=[a-zà-ÿ])-\s+(?=[a-zà-ÿ])', '', text))
    return ' '.join(unicodedata.normalize('NFKD', text).encode('ascii','ignore').decode().casefold().split())

def build_patch(items, proposal_bytes):
    """Build immutable draft rows from authenticated proposal and base records."""
    if not isinstance(proposal_bytes, bytes) or digest(proposal_bytes) != PROPOSAL_SHA:
        raise ValueError('untrusted typography proposal')
    proposal = json.loads(proposal_bytes)
    if (proposal.get('source_id') != SOURCE or proposal.get('publication') != BASE
            or proposal.get('manifest_sha256') != BASE_SHA):
        raise ValueError('proposal source or base mismatch')
    rows = proposal.get('proposals')
    if not isinstance(rows,list) or len(rows) != 39:
        raise ValueError('expected 39 reviewed candidate rows')
    if not isinstance(proposal.get('pending'), list) or [r.get('id') for r in proposal['pending']] != [PENDING_ID]:
        raise ValueError('pending glyph case must remain outside patch')
    byid = {}
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get('id'),str) or item['id'] in byid:
            raise ValueError('invalid or duplicate base ID')
        byid[item['id']] = item
    patches=[]; seen=set()
    for row in rows:
        item_id = row.get('id')
        if not isinstance(item_id,str) or item_id in seen or item_id == PENDING_ID:
            raise ValueError('invalid or duplicate patch ID')
        seen.add(item_id)
        old=byid.get(item_id)
        if (not old or old.get('source_id') != SOURCE or old.get('code') != row.get('code')
                or old.get('text') != row.get('previous_text')
                or digest(old['text'].encode()) != row.get('previous_text_sha256')
                or old.get('normalized_text') != normalize(old['text'])
                or not isinstance(old.get('review_events'),list)):
            raise ValueError('base item preimage mismatch')
        text=row.get('proposed_text')
        if (not isinstance(text,str) or text == old['text'] or digest(text.encode()) != row.get('proposed_text_sha256')
                or text != row.get('native_clip_text') or digest(text.encode()) != row.get('clip_text_sha256')):
            raise ValueError('candidate text is not bound to reviewed clip')
        evidence = old.get('evidence')
        if not isinstance(evidence,list): raise ValueError('missing evidence')
        indices=[i for i,e in enumerate(evidence) if isinstance(e,dict) and e.get('source_id')==SOURCE
                 and type(e.get('page')) is int and e['page']==row.get('page') and e.get('bbox')==row.get('bbox')
                 and e.get('excerpt')==old['text']]
        if len(indices)!=1: raise ValueError('evidence locator or excerpt mismatch')
        new=copy.deepcopy(old)
        new['text']=text; new['normalized_text']=normalize(text)
        new['evidence'][indices[0]]['excerpt']=text
        new['review_events'].append(copy.deepcopy(EVENT))
        patches.append({'item_id':item_id,'preimage_sha256':digest(canonical(old)),
                        'postimage_sha256':digest(canonical(new)),
                        'before_text':old['text'],'after_text':text,
                        'before_normalized_text':old['normalized_text'],'after_normalized_text':new['normalized_text'],
                        'evidence_index':indices[0], 'evidence_before':copy.deepcopy(old['evidence'][indices[0]]),
                        'evidence_after':copy.deepcopy(new['evidence'][indices[0]]), 'review_event':copy.deepcopy(EVENT)})
    return {'kind':'source-level-text-delta-draft-not-receipt','source_id':SOURCE,'publication':BASE,
            'manifest_sha256':BASE_SHA,'proposal_sha256':PROPOSAL_SHA,'count':len(patches),'patch':patches,
            'pending_ids':[PENDING_ID], 'actor_type':'automated',
            'limitations':['Draft only: visual review of all 39 clips is not complete.',
             'Original table context is preserved and can contain the former OCR/extraction text.',
             'No global uniqueness, hierarchy, relation preservation, receipt or successor is proven.',
             'The pending page 142 glyph case is deliberately excluded.']}

def apply_patch(items, delta_bytes, *, expected_sha256, base_id, base_sha256):
    """Apply authenticated patch to complete preimages in memory, failing closed."""
    if not isinstance(delta_bytes,bytes) or digest(delta_bytes) != expected_sha256:
        raise ValueError('untrusted delta')
    delta=json.loads(delta_bytes)
    if (base_id!=BASE or base_sha256!=BASE_SHA or delta.get('source_id')!=SOURCE
            or delta.get('publication')!=BASE or delta.get('manifest_sha256')!=BASE_SHA
            or delta.get('proposal_sha256')!=PROPOSAL_SHA or delta.get('kind')!='source-level-text-delta-draft-not-receipt'
            or delta.get('count')!=39 or delta.get('pending_ids')!=[PENDING_ID]):
        raise ValueError('delta identity mismatch')
    rows=delta.get('patch')
    if not isinstance(rows,list) or len(rows)!=39: raise ValueError('invalid patch rows')
    patches={}
    for row in rows:
        key=row.get('item_id') if isinstance(row,dict) else None
        if not isinstance(key,str) or key in patches or key==PENDING_ID: raise ValueError('duplicate or invalid target')
        patches[key]=row
    seen=set(); out=[]
    for old in items:
        if not isinstance(old,dict) or not isinstance(old.get('id'),str) or old['id'] in seen:
            raise ValueError('invalid or duplicate item')
        seen.add(old['id']);row=patches.get(old['id']);new=copy.deepcopy(old)
        if row:
            idx=row.get('evidence_index')
            if (old.get('source_id')!=SOURCE or digest(canonical(old))!=row.get('preimage_sha256')
                    or old.get('text')!=row.get('before_text') or old.get('normalized_text')!=row.get('before_normalized_text')
                    or not isinstance(old.get('review_events'),list) or type(idx) is not int or idx<0
                    or idx>=len(old.get('evidence',[])) or old['evidence'][idx]!=row.get('evidence_before')
                    or row.get('review_event')!=EVENT):
                raise ValueError('preimage mismatch')
            new['text']=row['after_text'];new['normalized_text']=normalize(new['text'])
            if new['normalized_text']!=row.get('after_normalized_text'): raise ValueError('normalization mismatch')
            evidence=copy.deepcopy(old['evidence'][idx]);evidence['excerpt']=new['text']
            if evidence!=row.get('evidence_after'): raise ValueError('evidence alteration mismatch')
            new['evidence'][idx]=evidence;new['review_events'].append(copy.deepcopy(EVENT))
            if digest(canonical(new))!=row.get('postimage_sha256'): raise ValueError('postimage mismatch')
        out.append(new)
    if not set(patches).issubset(seen): raise ValueError('missing target')
    return out
