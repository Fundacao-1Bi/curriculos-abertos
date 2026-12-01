"""One-item SC EI draft, based on the independently reviewed p.142 glyph.

This module only constructs/applies a bounded in-memory patch. It does not
admit a receipt, mutate a bundle or certify the printed position.
"""
import copy
import json

from sc_ei_typography_delta import BASE, BASE_SHA, SOURCE, PENDING_ID, canonical, digest, normalize

REVIEW_SHA = '7b9b721df221c1d92b75203f0b44185e872ab79c9e57c987cdd2b2c3290fabb4'
PROPOSAL_SHA = 'c8151b405ef56371b7d068864050ed65f4ffd24296eafa225930d47625a95f32'
EVENT = {'actor_type':'automated','actor_id':'agent:sc-ei-glyph-20261105',
         'method':'independent_visual_and_native_glyph_review',
         'at':'2026-11-05T09:08:27Z','result':'pending_documentary_review'}


def build_glyph_delta(items, proposal_bytes, review_bytes):
    if digest(proposal_bytes) != PROPOSAL_SHA or digest(review_bytes) != REVIEW_SHA:
        raise ValueError('untrusted glyph review inputs')
    proposal, review = json.loads(proposal_bytes), json.loads(review_bytes)
    if (proposal.get('source_id') != SOURCE or proposal.get('publication') != BASE
            or proposal.get('manifest_sha256') != BASE_SHA
            or review.get('source_id') != SOURCE or review.get('publication') != BASE
            or review.get('manifest_sha256') != BASE_SHA or review.get('proposal_sha256') != PROPOSAL_SHA
            or review.get('item_id') != PENDING_ID or review.get('pdf_page') != 142):
        raise ValueError('glyph review identity mismatch')
    rows = proposal.get('pending')
    if not isinstance(rows,list) or len(rows)!=1 or rows[0].get('id') != PENDING_ID:
        raise ValueError('unexpected pending proposal')
    row=rows[0]
    matches=[x for x in items if x.get('id')==PENDING_ID]
    if len(matches)!=1: raise ValueError('glyph item missing or duplicate')
    old=matches[0]; text=row.get('proposed_text')
    if (old.get('source_id')!=SOURCE or old.get('code')!='EI01CG02' or row.get('code')!=old['code']
            or old.get('text')!=row.get('previous_text') or digest(old['text'].encode())!=row.get('previous_text_sha256')
            or review.get('previous_text_sha256')!=row['previous_text_sha256']
            or not isinstance(text,str) or text==old['text'] or digest(text.encode())!=row.get('proposed_text_sha256')
            or review.get('proposed_text_sha256')!=row['proposed_text_sha256'] or review.get('bbox')!=row.get('bbox')
            or old.get('normalized_text')!=normalize(old['text']) or not isinstance(old.get('review_events'),list)):
        raise ValueError('glyph item or text preimage mismatch')
    evidence=old.get('evidence')
    if not isinstance(evidence,list): raise ValueError('missing evidence')
    indices=[i for i,e in enumerate(evidence) if isinstance(e,dict) and e.get('source_id')==SOURCE
             and type(e.get('page')) is int and e['page']==142 and e.get('bbox')==row['bbox'] and e.get('excerpt')==old['text']]
    if len(indices)!=1: raise ValueError('glyph evidence mismatch')
    idx=indices[0]; new=copy.deepcopy(old)
    new['text']=text; new['normalized_text']=normalize(text);new['evidence'][idx]['excerpt']=text
    new['review_events'].append(copy.deepcopy(EVENT))
    return {'kind':'source-level-glyph-delta-draft-not-receipt','source_id':SOURCE,'publication':BASE,
            'manifest_sha256':BASE_SHA,'proposal_sha256':PROPOSAL_SHA,'review_sha256':REVIEW_SHA,
            'item_id':PENDING_ID,'preimage_sha256':digest(canonical(old)),'postimage_sha256':digest(canonical(new)),
            'before_text':old['text'],'after_text':text,'evidence_index':idx,
            'evidence_before':copy.deepcopy(old['evidence'][idx]),'evidence_after':copy.deepcopy(new['evidence'][idx]),
            'review_event':copy.deepcopy(EVENT),
            'limitations':['Draft only; no receipt, successor or release approval.',
                           'Position, hierarchy, all other records and relations require separate review.',
                           'Historical extracted table context remains unchanged and may include prior extraction errors.']},new
