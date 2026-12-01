#!/usr/bin/env python3
"""Compare both ID sets: pinned PR adapter items with an EI position and prior census EI rows."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CENSUS = ROOT/'docs/evidence/source-audit-pr/pr-independent-denominator.json'
ADAPTER = ROOT/'data/manifests/uncoded/pr-items.json'
OUTPUT = Path(__file__).with_name('census-ei-set-comparison-20261105.json')
PINS = {CENSUS:'ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7',
        ADAPTER:'55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00'}


def compare(census, adapter):
    selected = [x for x in census['expected_entries'] if x.get('header','').startswith('ORGANIZADOR CURRICULAR')]
    selected_adapter = [x for x in adapter if any(p.get('stage') == 'EI' for p in x.get('positions',[]))]
    ids = [x['id'] for x in selected]
    adapter_ids = [x['id'] for x in selected_adapter]
    if len(ids)!=len(set(ids)) or len(adapter_ids)!=len(set(adapter_ids)):
        raise ValueError('duplicate identity in selected set')
    return {'census_count':len(ids), 'adapter_ei_count':len(adapter_ids),
            'census_only':sorted(set(ids)-set(adapter_ids)), 'adapter_only':sorted(set(adapter_ids)-set(ids))}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--verify',action='store_true');args=parser.parse_args()
    values=[]
    for p,pin in PINS.items():
        raw=p.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=pin: raise ValueError('input checksum differs: '+str(p))
        values.append(json.loads(raw))
    result={'source_id':'pr-referencial-eief-2025','census_sha256':PINS[CENSUS],'adapter_sha256':PINS[ADAPTER],
            'method':'Set of prior census rows with organizer header compared in both directions with all pinned adapter items with at least one EI position.',
            **compare(*values),
            'limitations':['Selection is based on prior census headings and adapter stage labels; source omissions or misclassified EF items are not detected.',
                           'Does not establish PDF physical completeness, item text or positions, source authenticity, relations or successor integrity.']}
    raw=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    if args.verify:
        if OUTPUT.read_bytes()!=raw: raise ValueError('report differs')
    else:
        with OUTPUT.open('xb') as f:f.write(raw)
    print(json.dumps({'census_count':result['census_count'],'adapter_ei_count':result['adapter_ei_count'],
                      'census_only':len(result['census_only']),'adapter_only':len(result['adapter_only']),'sha256':hashlib.sha256(raw).hexdigest()}))

if __name__=='__main__':main()
