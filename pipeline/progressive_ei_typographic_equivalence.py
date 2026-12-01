"""Bind reviewed EI line-wrap edits to a source cell and position proof.

This verifier only evaluates an already corrected item; it never mutates data.
"""
from __future__ import annotations
import hashlib,json,re
from pathlib import Path
from progressive_typographic_equivalence import _read
from progressive_literal_attestation import verify_literal_attestation
from typographic_span_proof import verify_typographic_span_package


def make_ei_typographic_sample_reviewer(root):
    root=Path(root).resolve()
    def verify(item,source,sample):
        try:
            proof=sample.get('typographic_equivalence')
            names=('candidate','review','sample','source_sidecar','component_census')
            if (sample.get('literal_text_in_page') is not False or not isinstance(proof,dict)
                or set(proof)!={'version',*names} or proof.get('version')!='reviewed-ei-line-wrap-spans/1'
                or sample.get('stage')!='EI' or sample.get('item_id')!=item.get('id')
                or sample.get('source_id')!=item.get('source_id') or source.get('id')!=item.get('source_id')
                or sample.get('artifact_sha256')!=source.get('sha256')
                or sample.get('text_sha256')!=hashlib.sha256(item['text'].encode()).hexdigest()):
                return False
            if not verify_literal_attestation(root,item,source,sample,position_only=True):
                return False
            pins={n:proof[n] for n in names}; pins['pdf']={'path':source['local_path'],'sha256':source['sha256']}
            # This version is deliberately scoped to the independently
            # reviewed SP EI primary census, not an arbitrary rehashed JSON.
            if (source.get('id') != 'sp-curriculo-eief-isbn' or
                pins['component_census'].get('sha256') != '6c652a2f66b47294dea83f62c38cdcb19077c902add042afe01ebe5cfcb0014a'):
                return False
            blobs={n:_read(root,p) for n,p in pins.items()}
            result=verify_typographic_span_package(candidate_bytes=blobs['candidate'],review_bytes=blobs['review'],sample_bytes=blobs['sample'],source_sidecar_bytes=blobs['source_sidecar'],pdf_bytes=blobs['pdf'],expected_hashes={n:pins[n]['sha256'] for n in ('candidate','review','sample','source_sidecar','pdf')})
            rows=[r for r in result['items'] if r['item_id']==item['id']]
            candidate=json.loads(blobs['candidate']);prior=json.loads(blobs['sample']);census=json.loads(blobs['component_census'])
            peer=json.loads(blobs['review'])
            creators={e.get('actor_id') for e in item.get('review_events',[]) if isinstance(e,dict)}
            creators.add(item.get('actor_id')); creators.discard(None)
            if not creators or peer.get('actor_id') in creators:
                return False
            old=[x for x in prior['samples'] if x.get('item_id')==item['id']]
            if (len(rows)!=1 or rows[0]['proposed_text_sha256']!=sample['text_sha256'] or len(old)!=1
                or old[0].get('code')!=item.get('code') or old[0].get('evidence')!=item.get('evidence')
                or candidate.get('source_sha256')!=source['sha256']
                or census.get('summary',{}).get('source_id')!=source['id']
                or census.get('summary',{}).get('source_sha256')!=source['sha256']):
                return False
            page=sample.get('page');part='EI — '+str(sample.get('component'))
            matches=[x for x in census.get('organizer_rows',[]) if x.get('part')==part and x.get('page')==page and item.get('code') in x.get('labels',[])]
            if len(matches)!=1:return False
            body=[e for e in item['evidence'] if e.get('page')==page and e.get('source_id')==source['id'] and e.get('evidence_role')!='code_locator']
            codes=[e for e in item['evidence'] if e.get('page')==page and e.get('source_id')==source['id'] and e.get('evidence_role')=='code_locator' and e.get('excerpt')==item.get('code')]
            import pymupdf
            with pymupdf.open(stream=blobs['pdf'],filetype='pdf') as pdf:
                compact=lambda s:re.sub(r'\s+','',s)
                if not any(pymupdf.Rect(b['bbox']).contains(pymupdf.Rect(c['bbox'])) and compact(pdf[page-1].get_text('text',clip=pymupdf.Rect(c['bbox'])))==compact(item['code']) for b in body for c in codes):return False
            return True
        except (KeyError,TypeError,ValueError,OSError,RuntimeError,IndexError,AttributeError,json.JSONDecodeError):
            return False
    return verify
