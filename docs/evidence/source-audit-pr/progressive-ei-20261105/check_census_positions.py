#!/usr/bin/env python3
"""Compare all previously inventoried PR-EI source positions with the pinned adapter.

Reads two existing small JSONs only. This checks binding, not the completeness
or physical correctness of the earlier automated PDF census.
"""
import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CENSUS = ROOT / 'docs/evidence/source-audit-pr/pr-independent-denominator.json'
ADAPTER = ROOT / 'data/manifests/uncoded/pr-items.json'
OUTPUT = Path(__file__).with_name('census-position-binding-20261105.json')
PINS = {CENSUS: 'ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7',
        ADAPTER: '55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00'}
SOURCE = 'pr-referencial-eief-2025'
PDF_SHA = 'ce72aefb003c006d41e0912bc0744eaf2fb6dfca941d6de716293b593a495f46'


def normalized(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', value)).strip().casefold()


def check_row(row, item):
    """Return explicit mismatch reasons; do not infer age in months or identity by code."""
    failures = []
    if item is None:
        return ['missing_id']
    if item.get('source_id') != SOURCE or item.get('artifact_sha256') != PDF_SHA:
        failures.append('source_or_artifact')
    if item.get('page') != row.get('page') or item.get('locator') != row.get('locator'):
        failures.append('page_or_locator')
    pos = item.get('positions')
    if not isinstance(pos, list) or len(pos) != 1:
        failures.append('position_cardinality')
    else:
        p = pos[0]
        prefix = 'ORGANIZADOR CURRICULAR – '
        if not row.get('header', '').startswith(prefix):
            failures.append('unknown_heading')
        elif (p.get('stage') != 'EI' or normalized(p.get('component') or '') != normalized(row.get('field') or '')
              or normalized(p.get('age_group') or '') != normalized(row['header'][len(prefix):])):
            failures.append('stage_field_or_age_label')
    evidence = item.get('evidence')
    if not isinstance(evidence, list) or len(evidence) != 1:
        failures.append('evidence_cardinality')
    else:
        e = evidence[0]
        if (e.get('source_id') != SOURCE or e.get('page') != row.get('page') or
            e.get('locator') != row.get('locator') or normalized(e.get('section') or '') != normalized(row.get('header') or '')):
            failures.append('evidence_binding')
    return failures


def produce(census, adapter):
    if census.get('source_id') != SOURCE or census.get('artifact_sha256') != PDF_SHA:
        raise ValueError('census source identity mismatch')
    rows = [row for row in census['expected_entries'] if row.get('header', '').startswith('ORGANIZADOR CURRICULAR')]
    ids = [row['id'] for row in rows]
    if len(ids) != 1936 or len(set(ids)) != len(ids):
        raise ValueError('unexpected or duplicate census identities')
    item_ids = [row['id'] for row in adapter]
    if len(item_ids) != len(set(item_ids)):
        raise ValueError('duplicate adapter identities')
    lookup = {row['id']: row for row in adapter}
    mismatches = [{'id': row['id'], 'failures': errors} for row in rows
                  if (errors := check_row(row, lookup.get(row['id'])))]
    strata = {}
    for row in rows:
        key = row['field'] + ' | ' + row['header']
        strata[key] = strata.get(key, 0) + 1
    return {'source_id': SOURCE, 'pdf_sha256': PDF_SHA, 'census_sha256': PINS[CENSUS],
            'adapter_sha256': PINS[ADAPTER], 'method': 'Compare every previously inventoried EI ID, source/hash, page, locator, stage, field, printed age label and evidence binding. Casefold, NFKC and collapse whitespace on labels.',
            'rows': len(rows), 'strata': dict(sorted(strata.items())), 'mismatches': mismatches,
            'limitations': ['The prior census is automated and may omit objectives or misidentify headers; no PDF re-extraction or visual review.',
                            'Does not independently validate source bboxes, exact objective text, relation preservation or a successor.',
                            'Labels are normalized; printed age ranges are not converted to month ranges.']}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    data = []
    for path, expected in PINS.items():
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError('input checksum differs: ' + str(path))
        data.append(json.loads(raw))
    result = produce(*data)
    raw = (json.dumps(result, ensure_ascii=False, indent=2) + '\n').encode()
    if args.verify:
        if OUTPUT.read_bytes() != raw:
            raise ValueError('report differs')
    else:
        with OUTPUT.open('xb') as f:
            f.write(raw)
    print(json.dumps({'rows': result['rows'], 'strata': len(result['strata']), 'mismatches': len(result['mismatches']), 'sha256': hashlib.sha256(raw).hexdigest()}))


if __name__ == '__main__':
    main()
