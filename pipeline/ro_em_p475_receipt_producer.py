"""Prepare the reviewed RO EM p.475 correction for a guarded source receipt.

This module does not admit a run or write by itself. The caller must acquire
an executor lease and isolated inputs before using the guarded receipt claim.
No sample, relation semantics, documentary reconciliation or successor is
approved by this preparation.
"""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path

from mt_ei_authenticated_base import _MAX_MANIFEST, _read_verified, collect_verified_base
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from to_ei_receipt_producer import build_metadata

ROOT = Path(__file__).resolve().parent.parent
BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
BASE = 'ca-update-eca79f490623fc39addc954989d5e83f'
SOURCE = 'ro-rcem-2022'
PDF_PATH = 'data/raw/RO/ro-rcem-2022.pdf'
PDF_SHA = '4e6ca6ac353d4ce8feb422048981198ef88300948483c504fd8fb9e3c4bb8f79'
PROPOSAL_PATH = 'docs/evidence/source-audit-ro/progressive-em-20261105/p475-proposal-20261105.json'
PROPOSAL_SHA = '38424feacd9e5180b70219bd92bda634f988e2619ecacafbe6b098ee59e6e828'
AUDIT_PATH = 'docs/evidence/source-audit-ro/progressive-em-20261105/p475-bindings-v2-20261105.json'
AUDIT_SHA = '5b45238b7ce294bcc0b84d0ed59970418ca092b2df2587e2a05af07959594a06'
TARGETS = {'ca:ro-rcem-2022:7122c6d5d68e42fb36b6', 'ca:ro-rcem-2022:c8e49e03125f27e79651'}
CODE = ('pipeline/ro_em_p475_receipt_producer.py', 'pipeline/mt_ei_authenticated_base.py',
        'pipeline/mt_ei_receipt_parts.py', 'pipeline/to_ei_receipt_producer.py',
        'pipeline/to_ei_receipt_scope.py', 'pipeline/to_ei_delta_apply.py',
        'pipeline/receipt_guarded_writer.py', 'pipeline/receipt_resource_plan.py',
        'pipeline/receipt_producer_fingerprint.py', 'pipeline/ingest.py', 'pipeline/runtime.py')


def _sha(raw): return hashlib.sha256(raw).hexdigest()
def _canonical(value): return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
def _hash(value): return _sha(_canonical(value))
def _code_hashes(): return {path: _sha((ROOT / path).read_bytes()) for path in CODE}
_LOADED = _code_hashes()


def apply_reviewed(local, relations, samples, proposal, audit):
    """Apply exact postimages and bind affected relationships/samples to audit.

    A changed sample is invalidated, never carried forward as approved. All
    relations are retained unchanged and remain pending semantic revalidation.
    """
    if (proposal.get('schema') != 'curriculos/ro-em-p475-proposal-v1'
        or proposal.get('base_sha256') != BASE_SHA or proposal.get('pdf_sha256') != PDF_SHA
        or audit.get('schema') != 'curriculos/ro-em-p475-binding-audit-v1'
        or audit.get('base_manifest_sha256') != BASE_SHA or audit.get('proposal_sha256') != PROPOSAL_SHA
        or audit.get('target_children') != [] or audit.get('target_occurrences') != {i: 1 for i in TARGETS}):
        raise ValueError('proposal or binding audit mismatch')
    changes = proposal.get('changes')
    if not isinstance(changes, list) or len(changes) != len(TARGETS) or {c.get('id') for c in changes} != TARGETS:
        raise ValueError('target set mismatch')
    changes_by_id = {c['id']: c for c in changes}
    found = set(); result = []
    for item in local:
        item_id = item.get('id')
        if item_id not in TARGETS:
            result.append(copy.deepcopy(item)); continue
        if item_id in found: raise ValueError('duplicate target')
        found.add(item_id); c = changes_by_id[item_id]
        before, after = c.get('preimage'), c.get('postimage')
        if (not isinstance(before, dict) or not isinstance(after, dict) or before != item
            or before.get('id') != item_id or after.get('id') != item_id
            or before.get('source_id') != SOURCE or after.get('source_id') != SOURCE
            or c.get('code') != before.get('code') or c.get('code') != after.get('code')
            or _hash(before) != c.get('preimage_sha256') or _hash(after) != c.get('postimage_sha256')
            or {k:v for k,v in before.items() if k not in ('text','normalized_text','evidence')}
                != {k:v for k,v in after.items() if k not in ('text','normalized_text','evidence')}):
            raise ValueError('target preimage or postimage mismatch')
        result.append(copy.deepcopy(after))
    if found != TARGETS: raise ValueError('target missing')
    relevant = []
    for relation in relations:
        members = relation.get('members')
        if not isinstance(members, list): raise ValueError('invalid relation members')
        ids = sorted({m.get('item_id') for m in members if isinstance(m,dict) and m.get('item_id') in TARGETS})
        if ids:
            relevant.append({'id': relation.get('id'), 'target_ids': ids, 'sha256': _hash(relation),
                             'origin': relation.get('origin'), 'publication_status': relation.get('publication_status'),
                             'technical_validation_status': relation.get('technical_validation_status'),
                             'pedagogical_review_status': relation.get('pedagogical_review_status')})
    if sorted(relevant, key=lambda x: x['id']) != sorted(audit.get('affected_relations', []), key=lambda x: x['id']):
        raise ValueError('affected relation audit mismatch')
    if not isinstance(samples,list) or any(not isinstance(s,dict) for s in samples): raise ValueError('invalid sample inventory')
    affected = [{'item_id': s.get('item_id'), 'code': s.get('code'), 'page': s.get('page'),
                 'literal_text_in_page': s.get('literal_text_in_page'), 'sha256': _hash(s)}
                for s in samples if s.get('item_id') in TARGETS]
    if sorted(affected,key=lambda s:s['item_id']) != sorted(audit.get('affected_verification_samples',[]),key=lambda s:s['item_id']):
        raise ValueError('affected sample audit mismatch')
    return result, copy.deepcopy(relations), affected


def _anchor(scoped):
    source = next(s for s in scoped['sources'] if s['id'] == SOURCE)
    item = next(i for i in scoped['items'] if i.get('id') == sorted(TARGETS)[0])
    position = item['positions'][0]; evidence = item['evidence'][0]
    return {'item_id':item['id'], 'source_id':SOURCE, 'uf':'RO', 'stage':position['stage'],
            'component':position.get('component') or position.get('area'), 'code':item['code'],
            'page':evidence['page'], 'artifact_sha256':source['sha256'], 'text_sha256':_sha(item['text'].encode()),
            'positions':copy.deepcopy(item['positions']), 'evidence':copy.deepcopy(item['evidence']),
            'literal_text_in_page':False, 'position_attestation':{}}


def prepare_reviewed_ro_em_payload(root, *, created_at):
    root = Path(root).resolve(strict=True)
    if _code_hashes() != _LOADED: raise ValueError('producer code changed')
    pins = [(BASE_PATH,BASE_SHA),(PDF_PATH,PDF_SHA),(PROPOSAL_PATH,PROPOSAL_SHA),(AUDIT_PATH,AUDIT_SHA)]
    raw = [_read_verified(root,path,digest,None,_MAX_MANIFEST) for path,digest in pins]
    manifest, proposal, audit = json.loads(raw[0]), json.loads(raw[2]), json.loads(raw[3])
    source = [s for s in manifest.get('sources',[]) if s.get('id') == SOURCE]
    if len(source)!=1 or source[0].get('uf')!='RO' or source[0].get('local_path')!=PDF_PATH or source[0].get('sha256')!=PDF_SHA:
        raise ValueError('source document binding mismatch')
    base = collect_verified_base(root, BASE_PATH, BASE_SHA, BASE, target_source=SOURCE, target_uf='RO')
    samples = manifest.get('verification',{}).get('samples')
    local, relations, affected = apply_reviewed(base['local'], base['relations'], samples, proposal, audit)
    selected = {SOURCE,*base['national_sources']}
    scoped = {'base_publication':BASE,'base_manifest_sha256':BASE_SHA,'target_source_ids':[SOURCE],
              'context_source_ids':base['national_sources'], 'sources':[s for s in manifest['sources'] if s['id'] in selected],
              'items':base['national']+local, 'relations':relations}
    schema_path, schema_sha = manifest['schema_path'], manifest['schema_sha256']
    if not _read_verified(root,schema_path,schema_sha,None,_MAX_MANIFEST): raise ValueError('empty schema')
    updated_by_id = {item['id']:item for item in local if item.get('id') in TARGETS}
    sample_candidates = [{'item_id':entry['item_id'], 'prior_sample_sha256':entry['sha256'],
                          'postimage_sha256':_hash(updated_by_id[entry['item_id']]),
                          'text_sha256':_sha(updated_by_id[entry['item_id']]['text'].encode()),
                          'status':'pending_literal_and_position_revalidation'} for entry in affected]
    provenance = {'method':'reviewed-ro-em-p475/1', 'base_manifest_sha256':BASE_SHA,
                  'proposal_sha256':PROPOSAL_SHA, 'binding_audit_sha256':AUDIT_SHA, 'source_pdf_sha256':PDF_SHA,
                  'producer_code_sha256':copy.deepcopy(_LOADED), 'invalidated_samples':affected,
                  'sample_revalidation_candidates':sample_candidates,
                  'affected_relations_pending_semantic_revalidation':copy.deepcopy(audit['affected_relations']),
                  'scope':'samples, semantic relations, documentary gates and successor remain unverified'}
    metadata = build_metadata(manifest,scoped,[_anchor(scoped)],base_sha=BASE_SHA,base_path=BASE_PATH,
                              target_source=SOURCE,created_at=created_at,
                              guarded_fingerprint=guarded_producer_fingerprint(root/schema_path),provenance=provenance)
    metadata['verification']['samples'] = []
    metadata['verification']['binding_scope'] = 'no sample approved; base samples require compositor revalidation'
    if _code_hashes()!=_LOADED: raise ValueError('producer code changed during preparation')
    for path,digest in [*pins,(schema_path,schema_sha)]: _read_verified(root,path,digest,None,_MAX_MANIFEST)
    plan = plan_receipt_resources(metadata,scoped['items'],relations)
    if plan['relation_count'] != len(relations): raise ValueError('writer would drop an affected relation')
    return {'metadata':metadata,'items':scoped['items'],'relations':relations,'plan':plan}


def write_reviewed_ro_em_payload(claim,payload):
    if (_code_hashes()!=_LOADED or not isinstance(payload,dict) or payload.get('plan')!=claim.plan
        or payload.get('metadata',{}).get('reviewed_delta_provenance',{}).get('producer_code_sha256')!=_LOADED):
        raise ValueError('claim or producer binding mismatch')
    return write_claimed_receipt(claim,payload['metadata'],payload['items'],payload['relations'])
