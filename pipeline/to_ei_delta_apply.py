"""Guarded pure replacement for the reviewed TO-EI text delta.

This module is intentionally not wired to the producer or database. Callers
must first authenticate inputs, immutable base, documentary proof and their
exclusive execution/retention policy. It does not generate a receipt.
"""
from __future__ import annotations
import copy
import hashlib
import json

SOURCE = 'to-dct-ei'
BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PROOF_SHA = '6f48eb1fc2bbdc37ff2952aba37e6a7d0fb3efa7c72ecfc14a02ef52df5ae90d'


def _same(a,b):
    # JSON equality keeps booleans distinct from numbers, and avoids float
    # equivalence being mistaken for exact preservation.
    return json.dumps(a,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)==json.dumps(b,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def _sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def apply_source(base_items, delta, evidence):
    """Return 459 ordered target records, or fail without modifying the inputs.

    Rechecks exact preimages, all untouched fields and review history. Relations
    are not an argument and are never recalculated by this pure transformation.
    """
    if (delta.get('source_id'),delta.get('base_publication'),delta.get('base_manifest_sha256'),delta.get('documentary_proof_sha256')) != (SOURCE,BASE,BASE_SHA,PROOF_SHA):
        raise ValueError('delta identity mismatch')
    if (evidence.get('source_id'),evidence.get('publication'),evidence.get('manifest_sha256')) != (SOURCE,BASE,BASE_SHA):
        raise ValueError('evidence identity mismatch')
    entries=evidence.get('entries'); replacements=delta.get('items')
    if not isinstance(entries,list) or not isinstance(replacements,list): raise ValueError('missing entries')
    approved={e['item_id']:e for e in entries}
    by_id={i['id']:i for i in replacements}
    originals={i['id']:i for i in base_items}
    if (len(entries)!=88 or len(approved)!=88 or len(replacements)!=459 or len(by_id)!=459
        or len(base_items)!=459 or len(originals)!=459 or set(by_id)!=set(originals)
        or not set(approved)<=set(originals)):
        raise ValueError('item set mismatch')
    out=[]
    for old in base_items:
        item_id=old['id']; new=by_id[item_id]
        if old.get('source_id')!=SOURCE or new.get('source_id')!=SOURCE: raise ValueError('foreign source')
        if item_id not in approved:
            if not _same(old,new): raise ValueError('unexpected unchanged item difference')
        else:
            entry=approved[item_id]
            if (old.get('code')!=entry.get('code') or new.get('code')!=entry.get('code')
                or old.get('text')!=entry.get('before_text') or new.get('text')!=entry.get('proposed_text')
                or _sha(old['text'])!=entry.get('before_sha256') or _sha(new['text'])!=entry.get('proposed_sha256')):
                raise ValueError('approved text or code mismatch')
            previous=old.get('review_events'); events=new.get('review_events')
            if not isinstance(previous,list) or not isinstance(events,list) or len(events)!=len(previous)+1 or not _same(events[:-1],previous):
                raise ValueError('review history mismatch')
            ev=events[-1]
            if not isinstance(ev,dict) or any(ev.get(k)!=v for k,v in {
                'actor_type':'automated','actor_id':'curriculos-abertos:to-ei-soft-hyphen-review',
                'method':'reviewed-soft-hyphen-spans/1','base_manifest_sha256':BASE_SHA,
                'base_publication':BASE,'documentary_proof_sha256':PROOF_SHA,
                'before_text_sha256':entry['before_sha256'],'after_text_sha256':entry['proposed_sha256'],
                'result':'canonical_text_corrected_with_original_evidence_preserved'}.items()):
                raise ValueError('correction event mismatch')
            before=copy.deepcopy(old);after=copy.deepcopy(new)
            for obj in (before,after): obj.pop('text'); obj.pop('review_events')
            if not _same(before,after): raise ValueError('non-text or non-history change')
        out.append(copy.deepcopy(new))
    return out
