"""Verify explicit, reviewed line-wrap edits without changing source evidence.

This is an isolated verifier, not an ingestion, receipt or publication path. The
caller pins all supplied byte artifacts, including the independent attestation.
A physical line break alone is never treated as authorization to remove a hyphen.
"""
from __future__ import annotations
import hashlib
import json
import re


def _digest(value):
    return hashlib.sha256(value).hexdigest()


def _digest_text(value):
    return _digest(value.encode('utf8'))


def verify_typographic_span_package(*, candidate_bytes, review_bytes, sample_bytes,
                                    source_sidecar_bytes, pdf_bytes, expected_hashes):
    """Return verified change identities or raise ValueError, without mutation.

    expected_hashes is an externally supplied binding, not computed from inputs
    to approve themselves. The original PDF, base sample and source sidecar stay
    unchanged. Exact span reconstruction and peer decisions are both required.
    """
    import pymupdf
    blobs = {'candidate':candidate_bytes,'review':review_bytes,'sample':sample_bytes,
             'source_sidecar':source_sidecar_bytes,'pdf':pdf_bytes}
    if not isinstance(expected_hashes, dict) or set(expected_hashes) != set(blobs):
        raise ValueError('explicit hashes for every input are required')
    for key, value in blobs.items():
        if not isinstance(value, bytes) or _digest(value) != expected_hashes[key]:
            raise ValueError(f'{key} checksum mismatch')
    candidate, review, sample, sidecar = (json.loads(blobs[k]) for k in ('candidate','review','sample','source_sidecar'))
    source = candidate.get('source_id')
    if not isinstance(source, str) or not source or candidate.get('kind')!='isolated-proposal-not-integrated':
        raise ValueError('invalid proposal identity')
    if (candidate.get('source_sha256')!=expected_hashes['pdf'] or review.get('source_sha256')!=expected_hashes['pdf']
            or sample.get('artifact_sha256')!=expected_hashes['pdf'] or sidecar.get('artifact_sha256')!=expected_hashes['pdf']
            or candidate.get('sample_sidecar_sha256')!=expected_hashes['sample']
            or candidate.get('input_sidecar_sha256')!=expected_hashes['source_sidecar']
            or review.get('candidate_sha256')!=expected_hashes['candidate']
            or candidate.get('base_manifest_sha256')!=sample.get('manifest_sha256')):
        raise ValueError('artifact binding mismatch')
    if (review.get('result') not in ('pass','pass_with_limits') or not review.get('actor_id')
            or review.get('actor_type') not in ('automated','human')):
        raise ValueError('independent review missing')
    records = candidate.get('items'); reviewed = review.get('items'); samples = sample.get('samples'); raw = sidecar.get('items')
    if any(not isinstance(value, list) for value in (records, reviewed, samples, raw)):
        raise ValueError('invalid item collection')
    def unique(rows, key):
        out={}
        for row in rows:
            name=key(row)
            if not isinstance(name,str) or not name or name in out: raise ValueError('duplicate or missing item identity')
            out[name]=row
        return out
    def original_key(row):
        if not isinstance(row, dict):
            raise ValueError('invalid source-sidecar item')
        # Newer sampling contracts may pin the corpus item ID directly. Keep
        # the historical section-derived identity for all existing sidecars.
        if 'item_id' in row:
            return row['item_id']
        return f'ca:{source}:section:{row.get("key","")}'
    originals=unique(raw,original_key)
    sampled=unique(samples,lambda row:row.get('item_id'))
    reviewed=unique(reviewed,lambda row:row.get('item_id'))
    proposals=unique(records,lambda row:row.get('item_id'))
    if set(proposals)!=set(reviewed) or review.get('samples')!=len(proposals):
        raise ValueError('review item coverage mismatch')
    results=[]; decision_count=0
    with pymupdf.open(stream=pdf_bytes,filetype='pdf') as pdf:
        for item_id,row in proposals.items():
            original=originals.get(item_id); old_sample=sampled.get(item_id); attestation=reviewed[item_id]
            if not original or not old_sample or any(v.get('source_id')!=source for v in (row,original,old_sample)):
                raise ValueError('item source mismatch')
            if row.get('code')!=original.get('code') or row.get('code')!=old_sample.get('code') or row.get('code')!=attestation.get('code'):
                raise ValueError('item code mismatch')
            before=row.get('before_text');after=row.get('proposed_text')
            if (not isinstance(before,str) or not isinstance(after,str) or before!=original.get('text')
                    or row.get('before_text_sha256')!=_digest_text(before)
                    or old_sample.get('text_sha256')!=_digest_text(before)
                    or row.get('proposed_text_sha256')!=_digest_text(after)
                    or row.get('position_change') is not False or row.get('code_change') is not False):
                raise ValueError('text, position or hash binding mismatch')
            changes=row.get('changes'); endorsed=attestation.get('joins')
            if not isinstance(changes,list) or not changes or not isinstance(endorsed,list) or len(changes)!=len(endorsed):
                raise ValueError('reviewed span count mismatch')
            endorsements={(e.get('stored'),e.get('adjudicated_word')) for e in endorsed
                          if e.get('source_line_boundary_confirmed') is True and e.get('semantic_decision')}
            repeated = len(endorsements) != len(endorsed)
            if repeated and (len(endorsements) != len({(e.get('stored'), e.get('adjudicated_word')) for e in endorsed})
                             or any(type(e.get('start')) is not int or type(e.get('end')) is not int for e in endorsed)
                             or len({(e['start'],e['end']) for e in endorsed}) != len(endorsed)):
                raise ValueError('ambiguous reviewer decisions')
            if attestation.get('non_target_text_unchanged') is not True or attestation.get('code_and_position_change_not_requested') is not True:
                raise ValueError('review scope mismatch')
            previous=0;chunks=[]
            for change in sorted(changes,key=lambda value:value.get('start',-1)):
                start,end=change.get('start'),change.get('end');old=change.get('printed_flattened');new=change.get('replacement')
                if (type(start)!=int or type(end)!=int or start<previous or end<=start or not isinstance(old,str)
                        or not isinstance(new,str) or before[start:end]!=old or change.get('decision')!='join'
                        or old.count('- ')!=1 or new!=old.replace('- ','',1) or (old,new) not in endorsements
                        or not change.get('decision_actor_id') or change.get('decision_actor_id')==review['actor_id']):
                    raise ValueError('unapproved span or transformation')
                left,right=old.split('- ',1)
                if not left or not right or not left.isalpha() or not right.isalpha():raise ValueError('not a lexical boundary')
                if repeated and sum(e.get('stored')==old and e.get('adjudicated_word')==new
                                    and e.get('start')==start+len(left)
                                    and e.get('end')==start+len(left)+2
                                    and e.get('source_line_boundary_confirmed') is True
                                    and bool(e.get('semantic_decision')) for e in endorsed)!=1:
                    raise ValueError('reviewed occurrence mismatch')
                proofs=change.get('primary_evidence')
                if not isinstance(proofs,list) or not proofs:raise ValueError('original line evidence missing')
                proof_valid=False
                for proof in proofs:
                    if not isinstance(proof,dict) or proof.get('source_id')!=source:continue
                    page=proof.get('page');box=proof.get('bbox')
                    if type(page)!=int or page!=attestation.get('page') or not 1<=page<=len(pdf) or not isinstance(box,list) or len(box)!=4:continue
                    if not any(e.get('source_id')==source and e.get('page')==page and e.get('bbox')==box
                               and e.get('evidence_role')!='code_locator' for e in old_sample.get('evidence',[]) if isinstance(e,dict)):continue
                    clip=pdf[page-1].get_text('text',clip=pymupdf.Rect(box))
                    boundary=proof.get('literal_physical_boundary')
                    pattern=re.escape(left)+r'-[ \t]*\n[ \t]*'+re.escape(right)
                    if (_digest_text(clip)==proof.get('clip_text_sha256') and isinstance(boundary,str)
                            and re.fullmatch(pattern,boundary,re.IGNORECASE) and boundary in clip):
                        if repeated:
                            ordinal=proof.get('boundary_ordinal'); occurrences=list(re.finditer(pattern,clip,re.IGNORECASE))
                            if (type(ordinal) is not int or ordinal < 0 or ordinal >= len(occurrences)
                                    or occurrences[ordinal].group()!=boundary
                                    or ordinal != sum(1 for prior in changes if prior.get('start', -1)<start
                                                      and prior.get('printed_flattened')==old)):
                                continue
                        proof_valid=True
                if not proof_valid:raise ValueError('primary line evidence mismatch')
                chunks.extend((before[previous:start],new));previous=end;decision_count+=1
            if ''.join(chunks)+before[previous:]!=after:raise ValueError('unlisted text change')
            results.append({'item_id':item_id,'before_text_sha256':_digest_text(before),'proposed_text_sha256':_digest_text(after),'verified_spans':len(changes)})
    if review.get('decisions')!=decision_count:raise ValueError('review decision count mismatch')
    return {'verified_items':len(results),'verified_spans':decision_count,'items':results,
            'limitations':['Verification does not install corrections, update samples or receipts, or approve a publication.',
                           'The independent attestation is accepted as the lexical review; the verifier cannot infer that a physical line-break hyphen is discretionary.']}
