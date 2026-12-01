"""Prepare a reviewed, source-limited SP correction batch without writing a corpus.

The fixed pins deliberately cover only 19 existing ECA records. This module is
not an ingestion, RAW receipt, publication or promotion path. A later guarded
integration must independently bind its actual transaction records to these
preimages and preserve all other items, relations and samples.
"""
from __future__ import annotations
import copy
import ast
import hashlib
import inspect
import json
import platform
import re
import unicodedata
from pathlib import Path

from distribution import canonical
from progressive_typographic_equivalence import make_typographic_sample_reviewer

BASE_ID = 'ca-update-eca79f490623fc39addc954989d5e83f'
SOURCE_ID = 'sp-curriculo-eief-isbn'
PINS = {
 'manifest': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'preimages': ('var/jobs/sp-eief-preimage-20261105/preimages.json','5a5e2589415d6b92112e3b2c136a5cc6032e0d732cb2e87087e5959c2eaa8700'),
 'proposal': ('docs/evidence/progressive-census-sp-eief-20261105/sample-review/hyphenation-delta-candidate.json','47cb2a3009103968752e197228cb1d27a058da480c32deea13e7f94ea2ce6d65'),
 'drafts': ('docs/evidence/progressive-census-sp-eief-20261105/sample-review/reviewed-sample-drafts-unbound-v4.json','ba171418c598a0d1f3f3b9276c94723c53c6e1d1c9fb167f095af611caa89ddb'),
}
REVISION = 'sp-reviewed-line-wrap-batch/1'
_RUNTIME_PATHS = tuple(Path(__file__).resolve().parent / name for name in
    ('sp_typographic_update.py','progressive_typographic_equivalence.py',
     'typographic_span_proof.py','position_evidence.py','distribution.py','ingest.py'))


def _runtime_pins():
    return {path.name:hashlib.sha256(path.read_bytes()).hexdigest() for path in _RUNTIME_PATHS}


_LOADED_RUNTIME_PINS = _runtime_pins()


def _normalize(text):
    return ' '.join(unicodedata.normalize('NFKD', re.sub(r'\u00ad\s*', '', re.sub(r'(?<=[a-zà-ÿ])-\s+(?=[a-zà-ÿ])', '', text))).encode('ascii', 'ignore').decode().casefold().split())


def _assert_normalizer_contract():
    """Compare syntax without importing ingest.py or installing its signal handlers."""
    parsed=ast.parse((_RUNTIME_PATHS[-1]).read_text())
    candidates=[node for node in parsed.body if isinstance(node,ast.FunctionDef) and node.name=='normalize']
    local=ast.parse(inspect.getsource(_normalize)).body[0]
    if len(candidates)!=1 or not isinstance(local,ast.FunctionDef):raise ValueError('Normalizer declaration missing')
    # Function names differ intentionally. No imports, calls or execution from
    # the producer file occur while comparing its exact argument/body syntax.
    if (ast.dump(candidates[0].args,include_attributes=False)!=ast.dump(local.args,include_attributes=False)
            or ast.dump(ast.Module(body=candidates[0].body,type_ignores=[]),include_attributes=False)
               !=ast.dump(ast.Module(body=local.body,type_ignores=[]),include_attributes=False)):
        raise ValueError('Producer normalizer changed; review required')


def digest(data):return hashlib.sha256(data).hexdigest()


def _read_pin(root, value):
    path, expected = value
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file() or resolved.stat().st_size > 64*1024*1024:
        raise ValueError('Pinned input path or size invalid')
    data = resolved.read_bytes()
    if digest(data) != expected:raise ValueError('Pinned input hash mismatch')
    return json.loads(data)


def prepare_sp_typographic_batch(root, raw_items):
    """Return 19 fully checked replacements and unbound sample drafts in memory.

    ``raw_items`` must contain precisely the 19 full target records, byte-value
    equivalent to their independently captured ECA preimages. Failure is atomic:
    the input list and its records are never modified, and no artifact is written.
    """
    if _runtime_pins() != _LOADED_RUNTIME_PINS:
        raise ValueError('Typographic producer changed after import')
    _assert_normalizer_contract()
    root = Path(root).resolve()
    values = {name:_read_pin(root,pin) for name,pin in PINS.items()}
    manifest, preimages, proposal, drafts = (values[k] for k in ('manifest','preimages','proposal','drafts'))
    if (manifest.get('id') != BASE_ID or preimages.get('base_publication') != BASE_ID
        or proposal.get('base_publication') != BASE_ID or drafts.get('base_publication') != BASE_ID
        or any(v.get('base_manifest_sha256') != PINS['manifest'][1] for v in (preimages,proposal,drafts))
        or preimages.get('kind') != 'selective-preimages-not-publication'
        or proposal.get('kind') != 'isolated-proposal-not-integrated'
        or drafts.get('kind') != 'unbound-reviewed-typographic-sample-drafts'):
        raise ValueError('Baseline or stage identity mismatch')
    sources = [s for s in manifest.get('sources',[]) if s.get('id') == SOURCE_ID]
    if len(sources)!=1:raise ValueError('Source is missing or duplicated in baseline')
    source = sources[0]
    if (any(v.get('source_id') != SOURCE_ID or v.get('source_sha256') != source.get('sha256')
            for v in (preimages,proposal,drafts)) or source.get('uf') != 'SP'):
        raise ValueError('Source or source artifact mismatch')
    if not isinstance(raw_items,list):raise ValueError('Raw items must be a bounded list')
    def by_id(rows):
        out={}
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get('id'),str) or row['id'] in out:
                raise ValueError('Missing or duplicate item ID')
            out[row['id']]=row
        return out
    raw=by_id(raw_items); entries=preimages.get('items'); proposals=proposal.get('items'); samples=drafts.get('samples')
    if not isinstance(entries,dict) or not isinstance(proposals,list) or not isinstance(samples,list):raise ValueError('Invalid stage input')
    proposed={};sample_by_id={}
    for row in proposals:
        key=row.get('item_id') if isinstance(row,dict) else None
        if not isinstance(key,str) or key in proposed:raise ValueError('Invalid proposal IDs')
        proposed[key]=row
    for row in samples:
        key=row.get('item_id') if isinstance(row,dict) else None
        if not isinstance(key,str) or key in sample_by_id:raise ValueError('Invalid sample IDs')
        sample_by_id[key]=row
    if len(raw)!=19 or set(raw)!=set(entries) or set(raw)!=set(proposed) or set(raw)!=set(sample_by_id):
        raise ValueError('Partial, extra or mismatched target item set')
    check = make_typographic_sample_reviewer(root)
    replacements=[];decisions=[]
    for item_id in sorted(raw):
        before=raw[item_id];entry=entries[item_id];change=proposed[item_id];sample=sample_by_id[item_id]
        if (not isinstance(entry,dict) or not isinstance(entry.get('payload'),dict)
            or digest(canonical(entry['payload'])) != entry.get('semantic_sha256')
            or canonical(before) != canonical(entry['payload'])
            or before.get('id')!=item_id or before.get('source_id')!=SOURCE_ID or before.get('uf')!='SP'
            or before.get('code')!=change.get('code') or before.get('text')!=change.get('before_text')
            or digest(before['text'].encode('utf8'))!=change.get('before_text_sha256')):
            raise ValueError('RAW item differs from the complete pinned preimage')
        after=copy.deepcopy(before);after['text']=change.get('proposed_text')
        if not isinstance(after['text'],str) or digest(after['text'].encode('utf8'))!=change.get('proposed_text_sha256'):
            raise ValueError('Proposed text hash mismatch')
        # The existing normalized search value must remain exact. No hidden
        # search-field, position, evidence, parent or metadata rewrite is made.
        if before.get('normalized_text')!=_normalize(after['text']):
            raise ValueError('Normalized text would change; explicit review required')
        if not check(after,source,sample):raise ValueError('Pinned typography/sample proof failed')
        assert {k:v for k,v in before.items() if k!='text'} == {k:v for k,v in after.items() if k!='text'}
        replacements.append(after)
        decisions.append({'item_id':item_id,'before_payload_sha256':entry['semantic_sha256'],
                          'before_text_sha256':change['before_text_sha256'],
                          'after_payload_sha256':digest(canonical(after)),
                          'after_text_sha256':change['proposed_text_sha256']})
    if _runtime_pins() != _LOADED_RUNTIME_PINS:
        raise ValueError('Typographic producer changed during verification')
    import pymupdf
    return {'kind':'verified-source-delta-not-receipt','revision':REVISION,
            'base_publication':BASE_ID,'base_manifest_sha256':PINS['manifest'][1],
            'source_id':SOURCE_ID,'source_sha256':source['sha256'],
            'input_pins':{name:pin[1] for name,pin in PINS.items()},
            'producer':{'code_sha256':dict(_LOADED_RUNTIME_PINS),'python':platform.python_version(),
                        'pymupdf':getattr(pymupdf,'__version__',None)},
            'records':replacements,'sample_drafts':copy.deepcopy([sample_by_id[id] for id in sorted(sample_by_id)]),
            'decisions':decisions,'limits':['No RAW receipt, database, candidate, publication or promotion is produced.',
             'Only these 19 exact preimages are handled; all other source records and relations require preservation proof.',
             'Sample drafts have literal_text_in_page=false and are not bound to a RAW artifact.',
             'The progressive gate independently requires position attestation; no source or UF acceptance is implied.']}


def apply_sp_batch_to_source(root, source_items, raw_samples):
    """Plan replacements within caller-supplied source items without writing.

    Preserve source order and every non-target payload. A previous sample for
    a corrected item is replaced only at the same scope; other samples of that
    changed item are explicitly invalidated, never carried with a stale text.
    This helper does not prove that the caller supplied a complete source. A
    caller must still establish the complete source inventory from verified RAW,
    bind the result to that receipt, preserve relations and unaffected sources,
    and use the guarded writer/executor.
    """
    if not isinstance(source_items,list) or not isinstance(raw_samples,list):
        raise ValueError('Bounded source items and raw samples must be lists')
    if len(source_items)>100000 or len(raw_samples)>10000:
        raise ValueError('Source or sample list exceeds bounded stage limits')
    seen=set();by_id={}
    for row in source_items:
        if (not isinstance(row,dict) or not isinstance(row.get('id'),str) or not row['id']
                or row['id'] in seen or row.get('source_id')!=SOURCE_ID):
            raise ValueError('Source item identity, scope or uniqueness invalid')
        seen.add(row['id']);by_id[row['id']]=row
    preimages=_read_pin(Path(root).resolve(),PINS['preimages'])
    expected=preimages.get('items')
    if not isinstance(expected,dict) or not set(expected).issubset(by_id):
        raise ValueError('One or more exact baseline items are absent')
    batch=prepare_sp_typographic_batch(root,[by_id[id] for id in sorted(expected)])
    replacements={row['id']:row for row in batch['records']}
    if len(replacements)!=19:raise ValueError('Invalid replacement count')
    def sample_key(row):
        if (not isinstance(row,dict) or row.get('source_id')!=SOURCE_ID or row.get('item_id') not in by_id
                or not isinstance(row.get('uf'),str) or not isinstance(row.get('stage'),str)
                or not (isinstance(row.get('component'),str) or row.get('component') is None)):
            raise ValueError('Raw sample scope or item identity invalid')
        item=by_id[row['item_id']]
        if (row['uf']!=item.get('uf') or row.get('artifact_sha256')!=batch['source_sha256']
                or 'code' not in row or row['code']!=item.get('code')
                or type(row.get('page')) is not int or row['page']<1
                or not isinstance(row.get('literal_text_in_page'),bool)
                or not any(isinstance(pos,dict) and pos.get('stage')==row['stage']
                           and (pos.get('component') or pos.get('area'))==row['component']
                           for pos in item.get('positions',[]))
                or not any(isinstance(e,dict) and e.get('source_id')==SOURCE_ID and e.get('page')==row['page']
                           and isinstance(e.get('excerpt'),str) and e['excerpt'].strip() for e in item.get('evidence',[]))):
            raise ValueError('Raw sample does not bind the source item, position and evidence')
        return (row['uf'],row['stage'],row['component'],row['item_id'])
    old={}
    for row in raw_samples:
        key=sample_key(row)
        if key in old:raise ValueError('Duplicate raw sample scope')
        old[key]=row
    drafts={}
    for row in batch['sample_drafts']:
        key=sample_key(row)
        if key in drafts or row.get('literal_text_in_page') is not False:
            raise ValueError('Invalid reviewed sample draft')
        drafts[key]=row
    if len(drafts)!=19:raise ValueError('Invalid reviewed sample count')
    retained=[];invalidated=[]
    for key,row in old.items():
        if key[3] not in replacements:
            retained.append(copy.deepcopy(row))
        else:
            invalidated.append({'key':list(key),'reason':('replaced_by_reviewed_draft' if key in drafts
                               else 'changed_item_requires_new_sample')})
    retained.extend(copy.deepcopy(drafts[key]) for key in sorted(drafts,key=str))
    result=[copy.deepcopy(replacements.get(row['id'],row)) for row in source_items]
    return {'kind':'verified-source-update-plan-not-receipt','revision':REVISION,
            'base_publication':batch['base_publication'],'base_manifest_sha256':batch['base_manifest_sha256'],
            'source_id':SOURCE_ID,'source_sha256':batch['source_sha256'],'producer':batch['producer'],
            'input_pins':batch['input_pins'],'items':result,'samples':retained,
            'changed_item_ids':sorted(replacements),'invalidated_samples':sorted(invalidated,key=lambda x:str(x['key'])),
            'limits':['In-memory source plan only; no RAW, bundle, database or publication is produced.',
                      'Input source completeness is not established by this helper; it must be proven against verified RAW.',
                      'Relations, source metadata and samples of other sources are not inputs and must be preserved by the caller.',
                      'Prior base samples outside the RAW still need independent transaction-level preservation.',
                      'An independent position attestation and all release gates remain required.']}
