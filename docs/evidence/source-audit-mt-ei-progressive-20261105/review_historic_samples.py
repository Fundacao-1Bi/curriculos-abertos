#!/usr/bin/env python3
"""Bind historic MT sample identities to reviewed postimages, without accepting them."""
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
PINS = {
    'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json': 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
    'docs/evidence/source-audit-mt-ei-progressive-20261105/existing-age-delta-draft-v2-20261105.json': '031a5be67889367e6571fc4c0c3d12cbd5258d53adff9986b9cfa809765897e7',
    'docs/evidence/source-audit-mt-ei-progressive-20261105/existing-cells-binding-20261105.json': '7a26a1794429d49d55f74c4000acaced67c7b7b34440440a347f83b4a7cfcd90',
    'docs/evidence/source-audit-mt-ei-progressive-20261105/relation-scope-audit-v2-20261105.json': '9a0e9a298211ead8e05f2504c87e92379253fee9990fbd34ef1201735936fa12',
}
SOURCE = 'mt-drc-ei-primario-2018'
PDF = '2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c'

def sha(value):
    return hashlib.sha256(value).hexdigest()

def object_hash(value):
    return sha(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())

def review(manifest, delta, proof, relation_audit):
    changes = delta['changes']; proof_rows = proof['rows']; samples = manifest['verification']['samples']
    by_id = {c['id']: c for c in changes}; by_proof = {r['id']: r for r in proof_rows}
    if len(changes) != 87 or len(by_id) != 87 or len(proof_rows) != 87 or len(by_proof) != 87 or set(by_id) != set(by_proof):
        raise ValueError('MT target inventories differ')
    affected = [s for s in samples if s.get('item_id') in by_id]
    if len(affected) != 23 or len({object_hash(s) for s in affected}) != 23:
        raise ValueError('historic sample inventory differs')
    rows = []
    relations = relation_audit['all_relations_with_mt_member_or_evidence']
    if (relation_audit.get('base_manifest_sha256') != PINS[next(iter(PINS))]
        or len(relations) != 87 or len({r['id'] for r in relations}) != 87):
        raise ValueError('historic relation inventory differs')
    for sample in affected:
        item_id = sample['item_id']; change = by_id[item_id]; after = change['after']; text_proof = by_proof[item_id]
        positions = after.get('positions'); evidences = after.get('evidence')
        if (object_hash(after) != change['after_sha256'] or after.get('id') != item_id
            or after.get('source_id') != SOURCE or sample.get('source_id') != SOURCE
            or sample.get('artifact_sha256') != PDF or sample.get('uf') != 'MT'
            or sample.get('code') != after.get('code') or sample.get('code') != text_proof.get('code')
            or sha(after['text'].encode()) != text_proof.get('text_sha256')
            or sample.get('page') not in text_proof.get('pages', [])
            or not isinstance(positions, list) or len(positions) != 1
            or sample.get('stage') != positions[0].get('stage')
            or sample.get('component') != positions[0].get('component')
            or not isinstance(evidences, list) or not any(e.get('source_id') == SOURCE and e.get('page') == sample['page'] for e in evidences)):
            raise ValueError('sample identity, text or position binding mismatch')
        pos = positions[0]; ev = pos.get('position_evidence')
        if (pos.get('position_origin') != 'explicit_printed_table_header' or not pos.get('age_group')
            or not pos.get('age_label') or not isinstance(ev, dict) or ev.get('source_id') != SOURCE
            or ev.get('excerpt') != pos['age_label'] or not isinstance(ev.get('page'), int)
            or not isinstance(ev.get('bbox'), list) or len(ev['bbox']) != 4):
            raise ValueError('sample printed header binding mismatch')
        matched = [r for r in relations if any(m.get('item_id') == item_id for m in r.get('members', []))]
        if (len(matched) != 1 or matched[0].get('local_member') is not True
            or matched[0].get('local_evidence') is not True
            or not any(m.get('item_id') == 'ca:br-bncc-2018:' + sample['code'] and m.get('role') == 'target'
                       for m in matched[0].get('members', []))):
            raise ValueError('sample national reference binding mismatch')
        rows.append({'item_id': item_id, 'code': sample['code'], 'historic_sample_sha256': object_hash(sample),
                     'postimage_sha256': change['after_sha256'], 'text_sha256': text_proof['text_sha256'],
                     'historic_page': sample['page'], 'text_pages': copy.deepcopy(text_proof['pages']),
                     'position_sha256': object_hash(pos), 'header_page': ev['page'],
                     'header_bbox': copy.deepcopy(ev['bbox']), 'age_group': pos['age_group'],
                     'existing_relation_id': matched[0]['id'],
                     'status': 'candidate_pending_successor_revalidation'})
    return {'schema': 'mt-ei-historic-sample-postimage-review/1', 'base_manifest_sha256': PINS[next(iter(PINS))],
            'age_delta_sha256': PINS[list(PINS)[1]], 'text_proof_sha256': PINS[list(PINS)[2]],
            'relation_audit_sha256': PINS[list(PINS)[3]],
            'pdf_sha256': PDF, 'sample_count': len(rows), 'accepted_samples': 0,
            'rows': sorted(rows, key=lambda r: (r['item_id'], r['historic_sample_sha256'])),
            'limitations': ['Automated binding of existing artifacts; no new literal or visual review.',
                            'Relation IDs/members are bound to a selected-field audit, not full payload or semantic review.',
                            'No successor, hierarchy, national release or sample approval is proved.']}

def main():
    values = []
    for name, expected in PINS.items():
        data = (ROOT / name).read_bytes()
        if sha(data) != expected:
            raise ValueError('pinned input changed: ' + name)
        values.append(json.loads(data))
    result = (json.dumps(review(*values), ensure_ascii=False, indent=2) + '\n').encode()
    out = HERE / 'historic-sample-postimage-review-v2-20261105.json'
    if sys.argv[1:] == ['--verify']:
        if out.read_bytes() != result:
            raise ValueError('report differs')
    elif not sys.argv[1:]:
        with out.open('xb') as f:
            f.write(result)
    else:
        raise ValueError('usage: review_historic_samples.py [--verify]')
    print(sha(result))

if __name__ == '__main__':
    main()
