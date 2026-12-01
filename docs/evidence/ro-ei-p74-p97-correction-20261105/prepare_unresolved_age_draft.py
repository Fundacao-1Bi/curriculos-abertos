#!/usr/bin/env python3
"""Prepare a non-ingestible conservative draft for 19 conflicting RO positions.

This does not adjudicate whether the printed code or the physical heading is
editorially correct. It removes the contradicted age-specific parent/position
from the proposed postimage and preserves both observations in source_context.
"""
import copy
import gzip
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'pipeline'))
from validate_artifact import validators

HERE = Path(__file__).parent
DIAG = HERE / 'age-position-eca-diagnostic-20261105.json'
OUT = HERE / 'unresolved-age-position-draft-20261105.json'
PDF = ROOT / 'data/raw/RO/ro-rcro-ei.pdf'
SCHEMA = ROOT / 'data/schema/1.1.0.json'
PINS = {'diagnostic': 'f1652a7477037bbb57c3a31a3534d1bfeb8e65e462293901b73423644c5464ed',
        'pdf': 'ab2d01a92bf251cd0f6177013a840543eb3ca837ede374f74b2c2d2f0abd355d',
        'schema': 'cfe3c8cf165f34faa7aa29fda55245df4ce1bfa47d3b4c8bde15eec6f588d5df',
        'base': 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'}

def digest(data): return hashlib.sha256(data).hexdigest()
def canonical(value): return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False).encode()
def require(condition, message):
    if not condition: raise ValueError(message)

def postimage(item, finding):
    require(digest(canonical(item)) == finding['before_sha256'], 'preimage mismatch')
    require(item['id'] == finding['id'] and item['code'] == finding['code'], 'identity mismatch')
    require(item['parent_id'] == finding['before_parent'] and len(item['positions']) == 1, 'parent or positions mismatch')
    require(item['positions'][0]['age_group'] == finding['before_age'], 'age mismatch')
    require(item.get('editorial_note') is None, 'existing editorial note needs explicit preservation')
    require(isinstance(item.get('source_context'), dict) and 'unresolved_age_conflict' not in item['source_context'],
            'existing source conflict requires explicit preservation')
    result = copy.deepcopy(item)
    result['parent_id'] = None
    result['positions'][0]['age_group'] = None
    result['editorial_note'] = ('Conflito documental de faixa etária não resolvido: o código impresso e o cabeçalho físico indicam grupos diferentes. '
        'Código e texto preservados; a faixa e o vínculo de grupo anterior não foram afirmados até adjudicação.')
    result['source_context']['unresolved_age_conflict'] = {
        'printed_code': finding['code'], 'page': finding['page'],
        'previous_code_based_age': finding['before_age'], 'previous_parent_id': finding['before_parent'],
        'physical_heading_age': finding['after_age'], 'physical_heading_parent_id': finding['after_parent'],
        'review': 'automated_primary_and_independent_review; editorial adjudication pending'}
    return result

def build():
    data = DIAG.read_bytes(); require(digest(data) == PINS['diagnostic'], 'diagnostic pin mismatch')
    require(digest(PDF.read_bytes()) == PINS['pdf'], 'PDF pin mismatch')
    require(digest(SCHEMA.read_bytes()) == PINS['schema'], 'schema pin mismatch')
    diag = json.loads(data); require(diag['base_manifest_sha256'] == PINS['base'], 'base pin mismatch')
    manifest = ROOT / 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
    require(digest(manifest.read_bytes()) == PINS['base'], 'manifest bytes mismatch')
    findings = diag['postimages']; require(len(findings) == 19 and len({x['id'] for x in findings}) == 19, 'unexpected findings')
    shard = diag['shard']; packed = (ROOT / shard['path']).read_bytes(); require(digest(packed) == shard['sha256'], 'shard pin mismatch')
    decoded = gzip.decompress(packed); require(digest(decoded) == shard['decoded_sha256'], 'decoded shard mismatch')
    records = [json.loads(line) for line in decoded.splitlines()]; require(len(records) == shard['records'], 'shard count mismatch')
    ids = {f['id'] for f in findings}; matches = [r for r in records if r.get('id') in ids]
    require(len(matches) == len(ids) and len({r['id'] for r in matches}) == len(ids), 'missing or duplicate target')
    by_id = {r['id']: r for r in matches}; validate = validators(ROOT)['Learning']
    changes = []
    for finding in findings:
        before = by_id[finding['id']]; after = postimage(before, finding); validate.validate(after)
        changes.append({'id': before['id'], 'before_sha256': digest(canonical(before)),
                        'after_sha256': digest(canonical(after)), 'after': after})
    return {'kind': 'ro-ei-unresolved-age-draft-not-ingestible', 'status': 'editorial_adjudication_pending',
            'source_id': 'ro-rcro-ei', 'input_sha256': PINS, 'changes': changes,
            'limitations': ['Not a receipt or accepted correction; no bundle or database changed.',
                            'Removing age-specific parent is a provisional ambiguity representation, not a hierarchy adjudication.',
                            'One shard only; relations, global IDs, samples and preservation in a successor remain unverified.',
                            'Critical risk remains and must block progressive/integral acceptance until adjudicated.']}

if __name__ == '__main__':
    output = (json.dumps(build(), ensure_ascii=False, indent=2) + '\n').encode()
    if '--verify' in sys.argv: require(OUT.read_bytes() == output, 'draft differs')
    else:
        with OUT.open('xb') as f: f.write(output)
    print(digest(output))
