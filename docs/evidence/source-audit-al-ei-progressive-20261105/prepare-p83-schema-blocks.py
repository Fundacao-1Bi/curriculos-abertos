#!/usr/bin/env python3
"""Build a review-only AL context delta; never writes a publication or receipt."""
import copy
import gzip
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PROPOSAL = HERE / 'p83-context-blocks-proposal-20261105.json'
SCHEMA = ROOT / 'data/schema/1.1.0.json'
MANIFEST_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PROPOSAL_SHA = '04fccb795ddefeeea7d684cb534224fa612fe3e0b2bf9b42e33c43934f6f05e5'
SCHEMA_SHA = 'cfe3c8cf165f34faa7aa29fda55245df4ce1bfa47d3b4c8bde15eec6f588d5df'
SOURCE = 'al-recal-ei-2019'
OBJECTIVES = ('ca:al-recal-ei-2019:e72574c3b61bf7bdd410',
              'ca:al-recal-ei-2019:083500426c83d1b3a734',
              'ca:al-recal-ei-2019:383fbe0bc45361281258')

def digest(b):
    return hashlib.sha256(b).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()

def normalize(text):
    return ' '.join(unicodedata.normalize('NFKD', re.sub(r'\u00ad\s*', '', re.sub(r'(?<=[a-zà-ÿ])-\s+(?=[a-zà-ÿ])', '', text))).encode('ascii', 'ignore').decode().casefold().split())

def build(proposal, objectives, existing_ids, schema):
    require(proposal.get('schema') == 'al-ei-p83-context-blocks-proposal-v1' and proposal.get('status') == 'draft_not_ingestible', 'Proposal identity')
    require(proposal.get('source_id') == SOURCE and proposal.get('input_sha256', {}).get('manifest') == MANIFEST_SHA, 'Source or base mismatch')
    blocks = proposal.get('blocks')
    require(isinstance(blocks, list) and len(blocks) == 3, 'Expected three blocks')
    require(tuple(b.get('objective_id') for b in blocks) == OBJECTIVES, 'Objective sequence mismatch')
    validator = Draft202012Validator({'$ref': '#/$defs/Learning', '$defs': schema['$defs']})
    results = []
    for index, block in enumerate(blocks):
        target = objectives.get(block['objective_id'])
        require(target is not None and target.get('id') == block['objective_id'] and target.get('source_id') == SOURCE and target.get('uf') == 'AL', 'Missing objective')
        require(target.get('kind') == 'objetivo_aprendizagem' and target.get('code') == block.get('objective_code'), 'Objective mismatch')
        require(block.get('page') == 83 and block.get('status') == 'draft_pending_independent_review', 'Invalid documentary state')
        require(isinstance(block.get('text'), str) and digest(block['text'].encode()) == block.get('text_sha256'), 'Text mismatch')
        require(isinstance(block.get('bbox'), list) and len(block['bbox']) == 4, 'Missing bbox')
        positions = target.get('positions')
        require(isinstance(positions, list) and len(positions) == 1 and positions[0].get('stage') == 'EI', 'Missing position')
        locator = f'p83/context-column:{index}/objective:{block["objective_code"]}'
        token = f'{SOURCE}|83|{locator}|uncoded'
        item_id = f'ca:{SOURCE}:{digest(token.encode())[:20]}'
        require(item_id not in existing_ids, 'ID collision in inspected shard')
        item = {'id': item_id, 'curriculum_id': target['curriculum_id'], 'source_id': SOURCE,
                'uf': 'AL', 'code': None, 'text': block['text'], 'normalized_text': normalize(block['text']),
                'editorial_note': 'Desdobramentos didáticos pedagógicos; vínculo ao objetivo requer validação de integração.',
                'kind': 'secao_normativa', 'parent_id': None, 'positions': copy.deepcopy(positions),
                'evidence': [{'source_id': SOURCE, 'page': 83, 'printed_page': None,
                              'section': 'Desdobramentos Didáticos Pedagógicos', 'excerpt': block['text'],
                              'locator': locator, 'bbox': copy.deepcopy(block['bbox']),
                              'method': 'pymupdf-column-context-draft'}],
                'extraction_revision': 'al-ei-p83-context-draft-v1',
                'extraction_status': 'pending_documentary_review',
                'technical_validation_status': 'pending_literal_and_documentary_verification',
                'pedagogical_review_status': 'not_reviewed', 'publication_status': 'extracted_candidate',
                'context_for_item_id': target['id'], 'context_for_code': target['code'],
                'preserved_section_id': proposal['preserved_section_id'],
                'aggregate_preimage_id': proposal['aggregate_preimage_id'],
                'review_events': [{'actor_type': 'automated', 'actor_id': 'curriculos-abertos:al-p83-context',
                                   'method': 'documentary-column-draft-v1', 'result': 'pending_review', 'at': None}]}
        validator.validate(item)
        results.append({'id': item_id, 'objective_sha256': digest(canonical(target)),
                        'postimage_sha256': digest(canonical(item)), 'postimage': item})
    require(len({r['id'] for r in results}) == 3, 'Duplicate new IDs')
    return {'schema': 'al-ei-p83-schema-context-delta-v1', 'status': 'draft_not_ingestible',
            'base_manifest_sha256': MANIFEST_SHA, 'proposal_sha256': PROPOSAL_SHA,
            'schema_sha256': SCHEMA_SHA, 'new_context_items': results,
            'preserve_ids': [proposal['preserved_section_id'], proposal['aggregate_preimage_id'], *OBJECTIVES],
            'limitations': ['Inspected shard only; global ID and references must be checked',
                            'No item is retired and no relation or sample is changed',
                            'Context linkage and positions require integration and documentary review',
                            'No receipt, publication, successor or beta approval']}

def load():
    raw = MANIFEST.read_bytes(); require(digest(raw) == MANIFEST_SHA, 'Manifest mismatch')
    proposal_raw = PROPOSAL.read_bytes(); require(digest(proposal_raw) == PROPOSAL_SHA, 'Proposal mismatch')
    manifest = json.loads(raw); proposal = json.loads(proposal_raw)
    schema_raw = SCHEMA.read_bytes()
    require(digest(schema_raw) == SCHEMA_SHA and manifest.get('schema_sha256') == SCHEMA_SHA, 'Schema hash')
    schema = json.loads(schema_raw)
    parts = [p for p in manifest['parts'] if p['path'].endswith('/items-00004.jsonl.gz')]
    require(len(parts) == 1, 'Shard identity')
    part = parts[0]; compressed = (ROOT / part['path']).read_bytes()
    require(digest(compressed) == part['sha256'], 'Shard hash')
    decoded = gzip.decompress(compressed); require(digest(decoded) == part['decoded_sha256'], 'Decoded shard hash')
    rows = [json.loads(line) for line in decoded.splitlines()]
    require(len(rows) == part['records'] and len({r['id'] for r in rows}) == len(rows), 'Shard count or IDs')
    return build(proposal, {r['id']: r for r in rows if r['id'] in OBJECTIVES}, {r['id'] for r in rows}, schema)

if __name__ == '__main__':
    print(json.dumps(load(), ensure_ascii=False, sort_keys=True, indent=2))
