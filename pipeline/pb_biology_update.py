"""Prepare a strictly bounded PB Biology delta; never writes a source or receipt.

The transformer is intentionally separate from ingestion and must not be used
as a receipt or as authorization to bypass stale-cache, resource or publication
guards. The public entry point validates pinned primary proofs before invoking
the in-memory transformation.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from distribution import canonical
from ingest import normalize

SOURCE_ID='pb-pcem'
SOURCE_SHA='d31b7a843ecef96921434877db1bf3955b6942a3125747b11059dc3765fe5db8'
RAW_ID='ca-ce95aa72db0a5084067e'
RAW_SHA='229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833'
PREFIX=f'ca:{SOURCE_ID}:section:'
SPLIT_KEY='pb-pcem-fgbx-biologia-linha-025-obj-03'
ADDED_KEY='pb-pcem-fgbx-biologia-linha-025-obj-04'
HYPHEN_KEYS=('pb-pcem-fgbx-biologia-linha-036-obj-02','pb-pcem-fgbx-biologia-linha-036-obj-04')
NEIGHBOR_KEY='pb-pcem-fgbx-biologia-linha-025-objeto'
PARENT_KEY='pb-pcem-fgbx-biologia-linha-018'
REVISION='pb-biology-source-delta/1'


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _by_id(items):
    result={}
    for item in items:
        if not isinstance(item,dict) or not isinstance(item.get('id'),str) or item['id'] in result:
            raise ValueError('Missing or duplicate input item ID')
        result[item['id']]=item
    return result


def _assemble_delta(raw_items, raw_relations, raw_samples, source, proof):
    """Internal pure transform; caller MUST validate proof and source first."""
    if not isinstance(raw_items,list) or not isinstance(raw_relations,list) or not isinstance(raw_samples,list):
        raise ValueError('Items, relations and samples must be lists')
    if not isinstance(source,dict) or source.get('id')!=SOURCE_ID or source.get('uf')!='PB' or source.get('sha256')!=SOURCE_SHA:
        raise ValueError('Source identity mismatch')
    items=_by_id(raw_items);preimages=proof['preimages']['items'];split=proof['split'];hyphens=proof['hyphens'];sample_rows=proof['sample_sidecar']['samples']
    strata={(s.get('stratum',{}).get('year'),s.get('stratum',{}).get('risk')) for s in sample_rows if isinstance(s,dict)}
    if len(sample_rows)!=9 or len({s.get('item_id') for s in sample_rows})!=9 or strata!={(year,risk) for year in (1,2,3) for risk in ('first','last','cross_page')}:
        raise ValueError('Incomplete or duplicated reviewed sample strata')
    expected={PREFIX+SPLIT_KEY,*(PREFIX+k for k in HYPHEN_KEYS),PREFIX+NEIGHBOR_KEY,PREFIX+PARENT_KEY}
    expected.update(s['item_id'] for s in sample_rows)
    # The complete pinned preimage set includes a preceding neighboring row.
    if set(preimages)!=expected|{PREFIX+'pb-pcem-fgbx-biologia-linha-025-obj-02'}:
        raise ValueError('Incomplete or extra pinned preimages')
    for item_id,entry in preimages.items():
        if not isinstance(entry,dict) or not isinstance(entry.get('payload'),dict) or entry.get('semantic_sha256')!=_sha(canonical(entry['payload'])):
            raise ValueError('Invalid preimage binding')
        if item_id not in items or canonical(items[item_id])!=canonical(entry['payload']):
            raise ValueError('Input differs from complete pinned preimage')
    old=items[PREFIX+SPLIT_KEY]
    if (PREFIX+ADDED_KEY in items or old.get('source_order')!=3017 or items[PREFIX+NEIGHBOR_KEY].get('source_order')!=3018
            or any(item.get('source_id')==SOURCE_ID and item.get('source_order')==3017.5 for item in raw_items)):
        raise ValueError('New ID or insertion order collision')
    if old.get('parent_id')!=PREFIX+PARENT_KEY or PREFIX+PARENT_KEY not in items:
        raise ValueError('Split parent missing or changed')
    # Splitting changes the semantic extent of the old ID. Do not silently
    # inherit a relation, child, or sample whose binding may cover both units.
    if any(item.get('parent_id')==old['id'] for item in raw_items):
        raise ValueError('Split item has dependent children')
    for relation in raw_relations:
        if not isinstance(relation,dict) or not isinstance(relation.get('members'),list):raise ValueError('Invalid relation')
        if any(not isinstance(m,dict) or m.get('item_id')==old['id'] for m in relation['members']):
            raise ValueError('Split item has relation or malformed member')
    changed_sample_ids={old['id'],*(PREFIX+key for key in HYPHEN_KEYS)}
    if any(not isinstance(s,dict) or s.get('item_id') in changed_sample_ids for s in raw_samples):
        raise ValueError('Changed item has sample or malformed sample; revalidation required')
    old_src=split['replacement']['preimage'];left=split['replacement']['value'];right=split['addition']['value']
    if (split.get('source_id')!=SOURCE_ID or split.get('source_sha256')!=SOURCE_SHA
            or split['replacement']['key']!=SPLIT_KEY or split['addition']['key']!=ADDED_KEY
            or old_src.get('key')!=SPLIT_KEY or old.get('text')!=old_src.get('text')
            or old.get('positions')!=old_src.get('positions') or old.get('kind')!=old_src.get('kind')
            or old.get('code')!=old_src.get('code') or old.get('text')!=left.get('text','')+' '+right.get('text','')
            or any(x.get('parent_key')!=PARENT_KEY or x.get('positions')!=old.get('positions') for x in (left,right))):
        raise ValueError('Split proof differs from source preimage')
    split_peer=proof['split_peer'];hyphen_peer=proof['hyphen_peer']
    replacements=[];decisions=[]
    for rec,item_id,order in ((left,PREFIX+SPLIT_KEY,3017),(right,PREFIX+ADDED_KEY,3017.5)):
        updated=copy.deepcopy(old);updated['id']=item_id;updated['structural_key']=rec['key'];updated['source_order']=order
        updated['text']=rec['text'];updated['normalized_text']=normalize(rec['text']);updated['evidence']=copy.deepcopy(rec['evidence'])
        # source_uncoded_items canonicalizes only the first locator to the
        # adapter record locator; preserve all other literal source fragments.
        updated['evidence'][0]['locator']=rec['locator']
        updated['source_context']=copy.deepcopy(rec['source_context']);updated['source_context']['split_review_status']='automated_peer_pass_with_limits'
        updated['review_events']=copy.deepcopy(old.get('review_events',[]))+[{'actor_type':'automated','actor_id':split_peer['actor_id'],
            'at':split_peer['reviewed_at'],'method':'source paragraph split and placement verified against pinned primary PDF',
            'result':'pass_with_limits','proof_sha256':proof['pins']['split_peer']}]
        replacements.append(updated)
        decisions.append({'item_id':item_id,'change':'split_paragraph','source_preimage_id':old['id'],
                          'payload_sha256':_sha(canonical(updated)),'text_sha256':_sha(updated['text'].encode())})
    changes={c['key']:c for c in hyphens['changes']}
    if set(changes)!=set(HYPHEN_KEYS):raise ValueError('Wrong typographic target set')
    for key in HYPHEN_KEYS:
        change=changes[key];before=items[PREFIX+key];pre=change['preimage'];op=change['change']
        if (before.get('structural_key')!=key or before.get('text')!=pre.get('text') or before.get('positions')!=pre.get('positions')
                or change['text_before_sha256']!=_sha(before['text'].encode())
                or before['text'].count(op['before'])!=1 or op.get('spaces_removed')!=1 or op.get('original_hyphen_retained') is not True
                or before['text'].replace(op['before'],op['after'],1)!=change.get('text_after')
                or _sha(change['text_after'].encode())!=change['text_after_sha256']):
            raise ValueError('Typographic preimage or transformation mismatch')
        updated=copy.deepcopy(before);updated['text']=change['text_after'];updated['normalized_text']=normalize(updated['text'])
        updated['canonical_text_policy']='Reviewed source line-wrap whitespace normalized; printed hyphen and literal evidence retained'
        updated['extraction_status']='reviewed_typographic_nonliteral';updated['technical_validation_status']='reviewed_typographic_nonliteral'
        updated['primary_typographic_equivalence']={'version':'pb-biology-reviewed-line-wrap/1','source_id':SOURCE_ID,'artifact_sha256':SOURCE_SHA,
            'item_key':key,'preimage_text_sha256':change['text_before_sha256'],'corrected_text_sha256':change['text_after_sha256'],
            'delta_path':PINS['hyphens'][0],'delta_sha256':proof['pins']['hyphens'],
            'peer_path':PINS['hyphen_peer'][0],'peer_sha256':proof['pins']['hyphen_peer'],
            'verification_path':PINS['hyphen_verification'][0],'verification_sha256':proof['pins']['hyphen_verification'],
            'evidence':'Pinned PDF physical line pair and independent automated visual peer review; see immutable PB proof files.'}
        updated['review_events']=copy.deepcopy(before.get('review_events',[]))+[{'actor_type':'automated','actor_id':hyphen_peer['actor_id'],
            'at':hyphen_peer['reviewed_at'],'method':'source line-wrap whitespace and retained hyphen reviewed against pinned primary PDF',
            'result':'pass_with_limits','proof_sha256':proof['pins']['hyphen_peer']}]
        # Deliberately keep the literal PDF evidence, source, ID, parent,
        # positions and ordering unchanged.
        if any(updated.get(field)!=before.get(field) for field in ('id','source_id','evidence','positions','parent_id','source_order','kind','code')):
            raise ValueError('Typographic patch changed a protected field')
        replacements.append(updated)
        decisions.append({'item_id':updated['id'],'change':'reviewed_hyphen_whitespace','source_preimage_id':before['id'],
                          'payload_sha256':_sha(canonical(updated)),'text_sha256':_sha(updated['text'].encode())})
    drafts=[]
    for sample in sample_rows:
        item=items.get(sample.get('item_id'))
        if (item is None or sample.get('source_id')!=SOURCE_ID or sample.get('artifact_sha256')!=SOURCE_SHA
                or sample.get('text')!=item.get('text') or sample.get('code')!=item.get('code')
                or sample.get('text_sha256')!=_sha(item['text'].encode()) or sample.get('position')!=item.get('positions')
                or sample.get('evidence')!=item.get('evidence') or sample.get('page')!=item['evidence'][0].get('page')):
            raise ValueError('Sample no longer binds the input record')
        draft=copy.deepcopy(sample);draft['historical_literal_text_in_page']=draft.get('literal_text_in_page')
        draft['literal_text_in_page']=False;draft['requires_successor_binding']=True;draft['historic_raw_sha256']=RAW_SHA
        drafts.append(draft)
    return {'kind':'verified-source-delta-not-receipt','revision':REVISION,'source_id':SOURCE_ID,'source_sha256':SOURCE_SHA,
            'historical_receipt':RAW_ID,'historical_receipt_sha256':RAW_SHA,'producer_pins':copy.deepcopy(proof['pins']),
            'records':replacements,'sample_drafts':drafts,'decisions':decisions,
            'limits':['No source adapter, cache, RAW receipt, database, candidate, publication or promotion is created.',
             'Corrected p325 text is not literal: ingestion and release must enforce the pinned source-typographic proof.',
             'Nine sample drafts must be rebound to the actual future receipt and revalidated; no old pin is changed.',
             'The update owner must prove exact preservation outside the target, revalidate relations, source_order and current cache configuration.',
             'The p317 paragraph ambiguity and full source census remain open; no UF or national acceptance is implied.']}

# Fixed identities refer to independent evidence produced before this module.
# Any deliberate source/peer revision requires review and a new producer pin.
PINS={
 'source_pdf':('data/raw/PB/pb-pcem.pdf',SOURCE_SHA),
 'historical_manifest':('data/bundles/ca-ce95aa72db0a5084067e.manifest.json',RAW_SHA),
 'preimages':('var/jobs/pb-biology-finalized-preimages-20261105/preimages.json','588fb58ea4ef26d558622e77a780210cd647de4f1f7759df1d7aa766352c3a3b'),
 'split':('docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/p322-delta-candidate.json','27c9feb5509904029f098250116370f75198b487b345dc0061489ff230d18c28'),
 'split_verification':('docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/p322-delta-verification.json','37be0d036a9b87c7acc69955b47353551cda9d2988b2d071b68987d0e04b6e3f'),
 'split_peer':('var/jobs/pb-pcem-biology-peer-20261105/p322-delta-peer-review.json','3d19f2d1725f69edfcdd3533f37a81bf78ab415d2dd122339f964568aee1aa2e'),
 'hyphens':('docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/p325-hyphen-delta-candidate.json','6192aa0a10b5c8d9b883a0e9e3f4d4047d00f2842d4e9f1ce965e243e58b7ab6'),
 'hyphen_verification':('docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/p325-hyphen-verification.json','2acba3af0ab4ad60aeda3ebec07314ce14d3ed46f9456443922cf259d0c13408'),
 'hyphen_peer':('var/jobs/pb-pcem-biology-peer-20261105/p325-hyphen-peer-review.json','cd6fdd16314348e7e89fad2e0e85d3a6df6822d15dd94ad61851f970650c7b79'),
 'sample_sidecar':('docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/biology-sample-sidecar.json','0eb250dc466f4e0ba3d514b9c30c13107f7a7cf945661110fdceed4514cebf41'),
 'sample_verification':('docs/evidence/source-audit-pb-pcem/progressive-biologia-20261105/biology-sample-verification.json','cb4c04238b170ad0e262abae08e46061c2aa85794d5950f8bb4c88163f60a956'),
 'sample_peer':('var/jobs/pb-biology-sample-peer-20261105/peer-review.json','7a8d52c7f7b27be58642d07f3008fcd7255b043033375670fbb650550e193cfa'),
}
_RUNTIME_FILES=('pb_biology_update.py','distribution.py','ingest.py','validate_artifact.py')


def _runtime_pins():
    root=Path(__file__).resolve().parent
    return {name:_sha((root/name).read_bytes()) for name in _RUNTIME_FILES}


_LOADED_RUNTIME_PINS=_runtime_pins()


def _read_pin(root,name):
    relative,pin=PINS[name]
    path=(root/relative).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.stat().st_size>32*1024*1024:
        raise ValueError('Proof file missing, too large or outside workspace: '+name)
    data=path.read_bytes()
    if _sha(data)!=pin:raise ValueError('Proof hash mismatch: '+name)
    return data


def _verify_reviewed_pdf(pdf_bytes, proof):
    """Independently bind the reviewed page excerpts and lines to PDF bytes."""
    import pymupdf
    split=proof['split'];hyphens=proof['hyphens'];samples=proof['sample_sidecar']['samples']
    with pymupdf.open(stream=pdf_bytes,filetype='pdf') as pdf:
        if len(pdf)!=867:raise ValueError('Unexpected primary PDF page count')
        for rec in (split['replacement']['value'],split['addition']['value']):
            for e in rec['evidence']:
                if e.get('source_id')!=SOURCE_ID or e.get('artifact_sha256')!=SOURCE_SHA or e.get('page') not in (322,323):raise ValueError('Split evidence identity invalid')
                clip=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']),sort=True)
                if not e.get('excerpt') or normalize(e['excerpt'])!=normalize(clip):raise ValueError('Split PDF clip mismatch')
        page=pdf[324]; lines=[]
        for block in page.get_text('dict')['blocks']:
            for line in block.get('lines',[]):
                x,y,x2,y2=line['bbox'];text=''.join(v['text'] for v in line['spans']).strip()
                if 246.5<x<248 and text:lines.append({'text':text,'bbox':[round(v,5) for v in line['bbox']]})
        lines.sort(key=lambda l:l['bbox'][1])
        for change in hyphens['changes']:
            left,right=change['line_before'],change['line_after'];op=change['change']
            indices=[i for i in range(len(lines)-1) if lines[i]==left and lines[i+1]==right]
            if (len(indices)!=1 or not left['text'].endswith(op['before'].split(' ')[0])
                    or not right['text'].startswith(op['before'].split(' ')[1])
                    or not 0<=right['bbox'][1]-left['bbox'][3]<4):
                raise ValueError('Typographic source lines or adjacency mismatch')
        import re
        for sample in samples:
            year=sample['stratum']['year'];positions=[p for p in sample['position'] if p.get('stage')=='EM' and p.get('component')=='Biologia' and p.get('years')==[year]]
            if len(positions)!=1:raise ValueError('Sample year/position mismatch')
            position=positions[0].get('position_evidence')
            if not isinstance(position,dict) or position.get('source_id')!=SOURCE_ID or position.get('artifact_sha256')!=SOURCE_SHA:raise ValueError('Sample position evidence mismatch')
            p=position['page'];clip=pdf[p-1].get_text('text',clip=pymupdf.Rect(position['bbox']),sort=True)
            if normalize(position['excerpt']) not in normalize(clip) or not re.match(rf'^{year}(?:ª|a\.)',re.sub(r'\s+','',position['excerpt']).casefold()):
                raise ValueError('Printed sample year not verified')
            for e in sample['evidence']:
                if e.get('source_id')!=SOURCE_ID or e.get('artifact_sha256')!=SOURCE_SHA:raise ValueError('Sample source evidence mismatch')
                clip=pdf[e['page']-1].get_text('text',clip=pymupdf.Rect(e['bbox']),sort=True)
                if not e.get('excerpt') or normalize(e['excerpt']) not in normalize(clip):raise ValueError('Sample source clip mismatch')


def _bind_complete_raw(root, raw_items, raw_relations, raw_samples, source, relative, expected_sha):
    """Bind actual arrays to a checksum-verified source-update receipt.

    A plausible item count or selected preimages are insufficient: every input
    record, relation, sample and source payload must equal the verified RAW.
    """
    import gzip
    from validate_artifact import validate_artifact
    if (not isinstance(relative,str) or not relative or Path(relative).is_absolute()
            or not isinstance(expected_sha,str) or len(expected_sha)!=64
            or any(c not in '0123456789abcdef' for c in expected_sha)):
        raise ValueError('Invalid RAW receipt pin')
    path=(root/relative).resolve();bundle_root=(root/'data/bundles').resolve()
    if not path.is_relative_to(bundle_root) or not path.is_file():raise ValueError('RAW receipt outside bundle storage')
    content=path.read_bytes()
    if _sha(content)!=expected_sha:raise ValueError('RAW receipt checksum mismatch')
    manifest=json.loads(content)
    if (manifest.get('format')!='curriculos-abertos/sharded-v1' or manifest.get('publication_kind')!='source_update_receipt'
            or manifest.get('target_source_ids')!=[SOURCE_ID] or not isinstance(manifest.get('id'),str)
            or not isinstance(manifest.get('base_publication'),str) or not manifest.get('base_publication')
            or not isinstance(manifest.get('base_publication_sha256'),str) or len(manifest['base_publication_sha256'])!=64):
        raise ValueError('RAW receipt scope or base invalid')
    if not isinstance(raw_items,list) or not isinstance(raw_relations,list) or not isinstance(raw_samples,list):
        raise ValueError('RAW collections must be lists')
    if len(raw_items)!=manifest.get('item_count') or len(raw_relations)!=manifest.get('relation_count'):
        raise ValueError('RAW collection counts differ from receipt')
    matching=[v for v in manifest.get('sources',[]) if isinstance(v,dict) and v.get('id')==SOURCE_ID]
    if len(matching)!=1 or canonical(source)!=canonical(matching[0]):raise ValueError('RAW source metadata mismatch')
    verification=manifest.get('verification')
    if not isinstance(verification,dict) or canonical(raw_samples)!=canonical(verification.get('samples')):
        raise ValueError('RAW sample collection mismatch')
    # Compare all input arrays to the bytes read from each verified shard.
    # Canonicalizing both parsed objects avoids JavaScript/Python object-key
    # ordering differences without treating different numeric values as equal.
    import io
    indices={'items':0,'relations':0};inputs={'items':raw_items,'relations':raw_relations}
    collections={'items':hashlib.sha256(),'relations':hashlib.sha256()}
    for part in manifest['parts']:
        kind=part.get('kind')
        if kind not in indices:raise ValueError('Unknown RAW shard kind')
        shard=(root/part['path']).resolve()
        if not shard.is_relative_to(bundle_root) or not shard.is_file():raise ValueError('RAW shard outside bundle storage')
        expected_bytes=part.get('bytes');expected_decoded=part.get('decoded_bytes');expected_records=part.get('records')
        if (type(expected_bytes) is not int or not 0<expected_bytes<=50*1024*1024
                or type(expected_decoded) is not int or not 0<expected_decoded<=28*1024*1024
                or type(expected_records) is not int or not 0<expected_records<=5000):
            raise ValueError('RAW shard bounds invalid')
        with shard.open('rb') as stream:
            compressed=stream.read(expected_bytes+1)
        if len(compressed)!=expected_bytes or _sha(compressed)!=part.get('sha256'):
            raise ValueError('RAW compressed shard checksum mismatch')
        decoded=hashlib.sha256();count=size=0
        with gzip.GzipFile(fileobj=io.BytesIO(compressed),mode='rb') as stream:
            for line in stream:
                size+=len(line);count+=1
                if size>expected_decoded or count>expected_records or len(line)>8*1024*1024:
                    raise ValueError('RAW decoded shard exceeds bound')
                decoded.update(line);collections[kind].update(line);index=indices[kind]
                if index>=len(inputs[kind]) or canonical(json.loads(line))!=canonical(inputs[kind][index]):
                    raise ValueError('RAW '+kind+' record mismatch')
                indices[kind]+=1
        if size!=expected_decoded or count!=expected_records or decoded.hexdigest()!=part.get('decoded_sha256'):
            raise ValueError('RAW decoded shard checksum mismatch')
    if any(indices[k]!=len(inputs[k]) for k in indices):raise ValueError('RAW collection truncated')
    if any(collections[k].hexdigest()!=manifest.get('content_identity',{}).get(f'{k}_jsonl_sha256') for k in indices):
        raise ValueError('RAW collection identity mismatch')
    # Also validate all schemas, source/UF/stage, parents and relation members.
    validation=validate_artifact(root,path)
    if validation.get('artifact_sha256')!=expected_sha:raise ValueError('RAW validation identity mismatch')
    return {'id':manifest['id'],'artifact_sha256':expected_sha,'path':relative,
            'base_publication':manifest['base_publication'],'base_publication_sha256':manifest['base_publication_sha256']}


def prepare_pb_biology_batch(root, raw_items, raw_relations, raw_samples, source):
    """Prepare the four PB records and nine unbound sample drafts in memory.

    Only the fixed historical RAW is accepted. Its complete item, relation,
    sample and source arrays and the 15 pinned preimages must match. Existing relations or samples to the split record
    block the operation. This is an intermediate source delta, NOT a receipt:
    the producer must later validate current cache, ECA context and isolation.
    """
    if _runtime_pins()!=_LOADED_RUNTIME_PINS:raise ValueError('Producer changed after import')
    root=Path(root).resolve();blobs={name:_read_pin(root,name) for name in PINS}
    values={name:json.loads(data) for name,data in blobs.items() if name!='source_pdf'}
    # Until the guarded ECA receipt producer is integrated, never accept a
    # caller-chosen manifest: a self-selected checksum does not prove origin.
    raw_binding=_bind_complete_raw(root,raw_items,raw_relations,raw_samples,source,
                                   PINS['historical_manifest'][0],RAW_SHA)
    manifest=values['historical_manifest'];preimages=values['preimages'];split=values['split'];hyphens=values['hyphens'];sidecar=values['sample_sidecar']
    if (manifest.get('id')!=RAW_ID or manifest.get('publication_kind')!='source_update_receipt'
            or preimages.get('kind')!='selective-preimages-not-publication' or preimages.get('historical_receipt')!=RAW_ID
            or preimages.get('historical_receipt_sha256')!=RAW_SHA or preimages.get('source_id')!=SOURCE_ID
            or preimages.get('source_sha256')!=SOURCE_SHA or preimages.get('sample_sidecar_sha256')!=PINS['sample_sidecar'][1]
            or sidecar.get('kind')!='progressive-sample-sidecar-not-publication' or sidecar.get('publication')!=RAW_ID
            or sidecar.get('manifest_sha256')!=RAW_SHA or sidecar.get('source_id')!=SOURCE_ID or sidecar.get('artifact_sha256')!=SOURCE_SHA):
        raise ValueError('Source or receipt proof identity mismatch')
    for name,delta,verification,peer in (('split',split,values['split_verification'],values['split_peer']),
                                         ('hyphens',hyphens,values['hyphen_verification'],values['hyphen_peer'])):
        if (verification.get('candidate_passed') is not True or verification.get('delta_sha256')!=PINS[name][1]
                or not isinstance(verification.get('negative_controls'),list) or not verification['negative_controls']
                or any(c.get('rejected') is not True for c in verification['negative_controls'])
                or peer.get('actor_type')!='automated' or not peer.get('actor_id') or peer.get('verdict')!='pass_with_limits'
                or peer.get('source_sha256')!=SOURCE_SHA or peer.get('candidate_sha256')!=PINS[name][1]
                or delta.get('source_id')!=SOURCE_ID or delta.get('source_sha256',delta.get('artifact_sha256'))!=SOURCE_SHA):
            raise ValueError('Reviewed proof invalid: '+name)
    sample_verification,sample_peer=values['sample_verification'],values['sample_peer']
    if (sample_verification.get('status')!='passed_with_limits' or sample_verification.get('sidecar_sha256')!=PINS['sample_sidecar'][1]
            or not sample_verification.get('negative_controls') or any(c.get('rejected') is not True for c in sample_verification['negative_controls'])
            or sample_peer.get('status')!='pass_with_limits' or sample_peer.get('actor_type')!='automated'
            or not sample_peer.get('actor_id') or sample_peer.get('source_sha256')!=SOURCE_SHA
            or sample_peer.get('sample_sidecar_sha256')!=PINS['sample_sidecar'][1]):
        raise ValueError('Sample proof invalid')
    sample_reviews={x['item_id']:x for x in sample_peer.get('samples',[])}
    if len(sample_reviews)!=9:raise ValueError('Sample peer review incomplete')
    for sample in sidecar['samples']:
        review=sample_reviews.get(sample['item_id'],{})
        if (review.get('text_sha256')!=sample.get('text_sha256') or review.get('year')!=sample.get('stratum',{}).get('year')
                or review.get('risk')!=sample.get('stratum',{}).get('risk') or review.get('bound_to_raw') is not True
                or review.get('fragments_and_continuity_passed') is not True):
            raise ValueError('Sample peer binding mismatch')
    if not isinstance(raw_items,list) or sum(i.get('source_id')==SOURCE_ID for i in raw_items if isinstance(i,dict))!=7070:
        raise ValueError('Complete PB source input required')
    _verify_reviewed_pdf(blobs['source_pdf'],{'split':split,'hyphens':hyphens,'sample_sidecar':sidecar})
    proof={'preimages':preimages,'split':split,'hyphens':hyphens,'sample_sidecar':sidecar,
           'split_peer':values['split_peer'],'hyphen_peer':values['hyphen_peer'],
           'pins':{name:pin[1] for name,pin in PINS.items()}}
    result=_assemble_delta(raw_items,raw_relations,raw_samples,source,proof)
    from validate_artifact import validators
    schema=validators(root,'1.1.0')
    for item in result['records']:schema['Learning'].validate(item)
    if _runtime_pins()!=_LOADED_RUNTIME_PINS:raise ValueError('Producer changed during verification')
    result['producer']={'code_sha256':dict(_LOADED_RUNTIME_PINS),'proof_paths':{name:pin[0] for name,pin in PINS.items()}}
    result['input_raw_binding']=raw_binding
    # A future guarded writer must include this complete delta identity in its
    # own candidate identity and preserve these pins; this module writes none.
    result['delta_sha256']=_sha(canonical(result))
    return result
