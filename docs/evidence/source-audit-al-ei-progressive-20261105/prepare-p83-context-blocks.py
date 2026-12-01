#!/usr/bin/env python3
"""Proposta documental, não ingerível: preserva os desdobramentos por coluna."""
import gzip
import hashlib
import json
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PDF = ROOT / 'data/raw/AL/al-recal-ei-2019.pdf'
MANIFEST = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
CONTEXT = HERE / 'p83-context-reconciliation-20261105.json'
MIGRATION = HERE / 'p83-migration-draft-20261105.json'
PINS = {
    'pdf': '2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11',
    'manifest': 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
    'context': '86083afe6b0352d5bc2aeb500f08db26b024fcf78f995c348e39aa7e23f18e59',
    'migration': '62a07fa5fbf6721660ceddb9eecd08aa54f880eb219287ec79be4b9d130cdc3a',
}
OBJECTIVES = (
    ('bebes', 'EI01EO01', 'ca:al-recal-ei-2019:e72574c3b61bf7bdd410', 4),
    ('criancas_bem_pequenas', 'EI02EO01', 'ca:al-recal-ei-2019:083500426c83d1b3a734', 3),
    ('criancas_pequenas', 'EI03EO01', 'ca:al-recal-ei-2019:383fbe0bc45361281258', 3),
)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def require(condition, message):
    if not condition:
        raise ValueError(message)

def verified(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, 'Input hash mismatch')
    return data

def propose(context, migration, objectives, extracted):
    require(context.get('schema') == 'al-ei-p83-context-reconciliation-v1', 'Unexpected context schema')
    require(context.get('status') == 'documentary_diagnostic_not_ingestible', 'Unexpected context status')
    require(migration.get('status') == 'draft_not_ingestible', 'Unexpected migration status')
    require(migration.get('base_manifest_sha256') == PINS['manifest'], 'Migration base mismatch')
    require(context.get('manifest_sha256') == PINS['manifest'] and context.get('pdf_sha256') == PINS['pdf'], 'Context pins mismatch')
    require(context.get('page') == 83 and len(context.get('columns', [])) == 3, 'Context scope mismatch')
    blocks = []
    for spec, column, text in zip(OBJECTIVES, context['columns'], extracted, strict=True):
        name, code, item_id, paragraphs = spec
        item = objectives.get(item_id)
        require(column['name'] == name and item and item['id'] == item_id, 'Column objective mismatch')
        require(item.get('source_id') == 'al-recal-ei-2019' and item.get('uf') == 'AL' and item.get('code') == code, 'Invalid objective identity')
        require(item.get('kind') == 'objetivo_aprendizagem' and any(e.get('page') == 83 for e in item.get('evidence', [])), 'Invalid objective evidence')
        require(text == column['text'] and sha(text.encode()) == column['text_sha256'], 'PDF clip mismatch')
        require(len(text.split('\n\n')) == paragraphs, 'Unexpected visible paragraph count')
        blocks.append({'column': name, 'objective_id': item_id, 'objective_code': code,
                       'page': 83, 'bbox': column['bbox'], 'text': text,
                       'text_sha256': sha(text.encode()), 'visible_paragraphs': paragraphs,
                       'status': 'draft_pending_independent_review'})
    return {'schema': 'al-ei-p83-context-blocks-proposal-v1', 'status': 'draft_not_ingestible',
            'input_sha256': dict(PINS), 'source_id': 'al-recal-ei-2019',
            'preserved_section_id': context['section']['id'], 'aggregate_preimage_id': context['aggregate']['id'],
            'blocks': blocks, 'migration_draft_sha256': PINS['migration'],
            'rules': ['Keep original section and aggregate preimage until migration and successor proofs',
                      'Preserve historical nested sample copies; active sample invalidation remains pending',
                      'Do not discard relation members or infer pedagogical acceptance'],
            'limitations': ['Native PDF extraction is not a substitute for independent visual transcription',
                            'Proposed blocks are not schema items, receipt or evidence of a successor',
                            'Completeness outside the three rectangles and global references require further review']}

def load():
    manifest = json.loads(verified(MANIFEST, PINS['manifest']))
    context = json.loads(verified(CONTEXT, PINS['context']))
    migration = json.loads(verified(MIGRATION, PINS['migration']))
    pdf = verified(PDF, PINS['pdf'])
    part = next(p for p in manifest['parts'] if p['path'].endswith('/items-00004.jsonl.gz'))
    compressed = verified(ROOT / part['path'], part['sha256'])
    data = gzip.decompress(compressed)
    require(sha(data) == part['decoded_sha256'], 'Decoded shard mismatch')
    rows = [json.loads(line) for line in data.splitlines()]
    require(len(rows) == part['records'], 'Shard count mismatch')
    ids = {s[2] for s in OBJECTIVES}
    selected = [item for item in rows if item.get('id') in ids]
    require(len(selected) == len(ids), 'Missing or duplicate objective')
    document = fitz.open(stream=pdf, filetype='pdf')
    try:
        page = document[82]
        clips = [page.get_text('text', clip=fitz.Rect(c['bbox']), sort=True) for c in context['columns']]
    finally:
        document.close()
    return propose(context, migration, {x['id']: x for x in selected}, clips)

if __name__ == '__main__':
    print(json.dumps(load(), ensure_ascii=False, sort_keys=True, indent=2))
