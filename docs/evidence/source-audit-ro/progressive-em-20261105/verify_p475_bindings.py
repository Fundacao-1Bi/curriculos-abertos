#!/usr/bin/env python3
"""Stream immutable ECA shards to audit two RO proposals; no candidate is written."""
import gzip, hashlib, json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
BASE = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PROPOSAL = Path(__file__).with_name('p475-proposal-20261105.json')
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PROPOSAL_SHA = '38424feacd9e5180b70219bd92bda634f988e2619ecacafbe6b098ee59e6e828'
TARGETS = {'ca:ro-rcem-2022:7122c6d5d68e42fb36b6', 'ca:ro-rcem-2022:c8e49e03125f27e79651'}

def sha(value): return hashlib.sha256(value).hexdigest()
def canonical(value): return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
def require(condition, message):
    if not condition: raise ValueError(message)

def safe_part(path):
    p = (ROOT / path).resolve(strict=True)
    require(p.is_relative_to(ROOT.resolve()) and p.is_file(), 'part outside workspace or not a file')
    return p

def rows(part):
    path = safe_part(part['path'])
    h = hashlib.sha256(); compressed_bytes = 0
    with path.open('rb') as f:
        while data := f.read(1024*1024): h.update(data); compressed_bytes += len(data)
    require(h.hexdigest() == part['sha256'] and compressed_bytes == part['bytes'], 'compressed shard mismatch')
    h = hashlib.sha256(); decoded_bytes = 0; records = 0
    with gzip.open(path, 'rb') as f:
        for line in f:
            h.update(line); decoded_bytes += len(line); records += 1
            yield json.loads(line)
    require(h.hexdigest() == part['decoded_sha256'] and decoded_bytes == part['decoded_bytes'] and records == part['records'], 'decoded shard mismatch')

def relation_mentions(record, targets=None):
    if targets is None: targets=TARGETS
    return sorted({m.get('item_id') for m in record.get('members', []) if isinstance(m,dict) and m.get('item_id') in targets})

def build():
    base_raw=BASE.read_bytes(); proposal_raw=PROPOSAL.read_bytes()
    require(sha(base_raw)==BASE_SHA and sha(proposal_raw)==PROPOSAL_SHA, 'manifest/proposal pin mismatch')
    manifest=json.loads(base_raw); proposal=json.loads(proposal_raw)
    require(proposal['base_sha256']==BASE_SHA, 'base binding mismatch')
    changes=proposal['changes']; require(len(changes)==len(TARGETS) and {c['id'] for c in changes}==TARGETS, 'target set mismatch')
    by_id={c['id']:c for c in changes}
    for id_, c in by_id.items():
        require(c['preimage']['id']==c['postimage']['id']==id_ and sha(canonical(c['preimage']))==c['preimage_sha256'] and sha(canonical(c['postimage']))==c['postimage_sha256'], 'proposal hash mismatch')
        require({k:v for k,v in c['preimage'].items() if k not in ('text','normalized_text','evidence')}=={k:v for k,v in c['postimage'].items() if k not in ('text','normalized_text','evidence')}, 'unexpected delta fields')
    counts=Counter(); target_parts={}; children=[]; relations=[]; part_counts=Counter()
    for part in manifest['parts']:
        require(part['kind'] in ('items','relations'), 'unexpected part kind')
        part_counts[part['kind']]+=1
        for row in rows(part):
            if part['kind']=='items':
                id_=row.get('id')
                if id_ in TARGETS:
                    counts[id_]+=1; require(sha(canonical(row))==by_id[id_]['preimage_sha256'], 'preimage differs from ECA'); target_parts.setdefault(id_,[]).append(part['path'])
                if row.get('parent_id') in TARGETS: children.append({'id':id_,'parent_id':row['parent_id']})
            else:
                ids=relation_mentions(row)
                if ids: relations.append({'id':row.get('id'),'target_ids':ids,'sha256':sha(canonical(row)),'origin':row.get('origin'),'publication_status':row.get('publication_status'),'technical_validation_status':row.get('technical_validation_status'),'pedagogical_review_status':row.get('pedagogical_review_status')})
    require(all(counts[id_]==1 for id_ in TARGETS), 'target missing or nonunique')
    samples=manifest.get('verification',{}).get('samples',[])
    require(isinstance(samples,list),'invalid samples')
    affected=[{'item_id':s.get('item_id'),'code':s.get('code'),'page':s.get('page'),'literal_text_in_page':s.get('literal_text_in_page'),'sha256':sha(canonical(s))} for s in samples if s.get('item_id') in TARGETS]
    return {'schema':'curriculos/ro-em-p475-binding-audit-v1','base_manifest_sha256':BASE_SHA,'proposal_sha256':PROPOSAL_SHA,'parts_verified':dict(part_counts),'target_occurrences':dict(counts),'target_parts':target_parts,'target_children':children,'affected_relations':relations,'affected_verification_samples':affected,'limitations':['Read-only binding audit; no receipt, update, successor, DB, or publication was produced.','Relations were identified by members and must be revalidated for changed texts; counts do not establish semantic correctness.','Existing samples require revalidation against postimages; literal flags were not changed.','Target uniqueness is ID uniqueness within ECA item shards; it does not prove source census completeness or unique curricular meaning.','Preservation outside target is a proposal property, not proof of a future writer or successor.']}

if __name__=='__main__': print(json.dumps(build(),ensure_ascii=False,sort_keys=True,indent=2))
