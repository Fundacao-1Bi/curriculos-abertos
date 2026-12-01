#!/usr/bin/env python3
"""Plan sample reanchoring after the DF split; never produces a receipt."""
import copy
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    'binding': ('sample-binding.json', '10b2c6b2ebdc01670c308788245290791b7ced360eaf106ca1057ba7a0f88bc9'),
    'delta': ('page100-split-delta-draft-v2-20261105.json', '2a02d5807ef8609023b2d6b147b34e9ea55a57bd32a004481fbede16659d3669'),
}
OLD = 'ca:df-cm-ei-2018:ae98ad1d10b9dd8a5702'
NEW = 'ca:df-cm-ei-2018:b9b533e11dda3abfaafa'
BASE = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
PDF = 'c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def plan(binding, delta):
    if (binding.get('manifest_sha256') != BASE or delta.get('base_manifest_sha256') != BASE
            or binding.get('source_sha256') != PDF or delta.get('source_pdf_sha256') != PDF
            or binding.get('source_id') != 'df-cm-ei-2018' or delta.get('source_id') != binding['source_id']
            or delta.get('kind') != 'source-level-split-draft-not-receipt'):
        raise ValueError('base or source binding mismatch')
    rows = binding.get('samples')
    if not isinstance(rows, list) or len(rows) != 45 or len({x['item_id'] for x in rows}) != 45:
        raise ValueError('historical sample set changed')
    selected = [x for x in rows if x['item_id'] == OLD]
    if len(selected) != 1 or delta.get('preimage_id') != OLD:
        raise ValueError('split preimage sample missing')
    old = selected[0]
    items = delta.get('postimages')
    if not isinstance(items, list) or len(items) != 2 or [x.get('id') for x in items] != [OLD, NEW]:
        raise ValueError('split postimage identities changed')
    if [sha(canonical(x)) for x in items] != delta.get('postimage_sha256'):
        raise ValueError('split postimage hash mismatch')
    if (old.get('text_sha256') != '93d9b6bbfaf6a5284b1fe00f87abf063b6c4071f95715fa8d90101d2abc3e951'
            or old.get('positions') != items[0].get('positions')
            or old.get('evidence', {}).get('excerpt') != ' '.join(x['text'] for x in items)):
        raise ValueError('old sample is not bound to split preimage')
    if any(x.get('source_id') != binding['source_id'] or x.get('positions') != old['positions']
           or len(x.get('evidence', [])) != 1 or x['evidence'][0].get('page') != 100
           or x['evidence'][0].get('excerpt') != x.get('text') for x in items):
        raise ValueError('postimage sample anchor mismatch')
    retained = [copy.deepcopy(x) for x in rows if x['item_id'] != OLD]
    proposed = []
    for item in items:
        sample = copy.deepcopy(old)
        sample.update(item_id=item['id'], code=item['code'], text_sha256=sha(item['text'].encode()),
                      positions=copy.deepcopy(item['positions']), evidence=copy.deepcopy(item['evidence'][0]),
                      status='draft_pending_successor_and_review')
        proposed.append(sample)
    return {
        'kind': 'sample-reanchoring-plan-not-receipt', 'base_manifest_sha256': BASE,
        'source_pdf_sha256': PDF, 'source_id': binding['source_id'],
        'invalidated_sample': copy.deepcopy(old), 'retained_other_sample_count': len(retained),
        'retained_other_samples_sha256': sha(canonical(retained)),
        'replacement_for_historical_selection': proposed[0], 'additional_cell_sample': proposed[1],
        'historical_sample_count_after_replacement': len(retained) + 1,
        'status': 'draft_not_accepted',
        'limitations': ['No receipt or successor is created; neither postimage exists in the pinned base.',
                        'The additional sample does not replace the independent source census.',
                        'All samples require binding to the actual successor and approval by the gate.',
                        'The second unmarked cell requires documented editorial adjudication.'],
    }


def main():
    inputs = {}
    for name, (filename, digest) in PINS.items():
        raw = (HERE / filename).read_bytes()
        if sha(raw) != digest:
            raise ValueError(f'{name} input hash mismatch')
        inputs[name] = json.loads(raw)
    result = plan(inputs['binding'], inputs['delta'])
    result['input_sha256'] = {k: v[1] for k, v in PINS.items()}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
