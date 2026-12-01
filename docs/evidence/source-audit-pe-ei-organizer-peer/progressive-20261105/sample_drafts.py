"""Choose source-local PE EI draft samples without changing the ECA artifact."""
import collections
import hashlib
import json
import pathlib

ROOT = pathlib.Path.cwd()
HERE = pathlib.Path(__file__).resolve().parent
BINDING = HERE / 'eca-binding.json'
SIDECAR = ROOT / 'data/manifests/uncoded/pe-ei-objectives-items.json'
EXPECTED_BINDING = '14a02cd9f755e851bf83068b1efdd3ac6689757a114a3158f98271d062e704d8'
EXPECTED_SIDECAR = '3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    binding_bytes, sidecar_bytes = BINDING.read_bytes(), SIDECAR.read_bytes()
    assert sha(binding_bytes) == EXPECTED_BINDING and sha(sidecar_bytes) == EXPECTED_SIDECAR
    binding, sidecar = json.loads(binding_bytes), json.loads(sidecar_bytes)
    index = {r['key']: r for r in sidecar if r.get('kind') == 'objetivo_aprendizagem'}
    assert len(index) == 115
    strata = collections.defaultdict(list)
    for item in binding['objectives']:
        source = index[item['sidecar_key']]
        assert source['code'] == item['code'] and sha(source['text'].encode()) == item['text_sha256']
        strata[(item['component'], item['age_group'])].append((item, source))
    assert len(strata) == 15
    drafts, missing = [], []
    for (component, age), options in sorted(strata.items()):
        eligible = [(x, y) for x, y in options if len(x['matching_code_and_text_ids']) == 1]
        if not eligible:
            missing.append({'component': component, 'age_group': age,
                            'candidate_codes': [x['code'] for x, _ in options]})
            continue
        # Pin deterministic selection to the existing candidate ID, not document order.
        item, source = min(eligible, key=lambda pair: sha(pair[0]['matching_code_and_text_ids'][0].encode()))
        drafts.append({'source_id': 'pe-curriculo-ei', 'artifact_sha256': binding['pins']['pdf'],
                       'item_id': item['matching_code_and_text_ids'][0], 'code': item['code'],
                       'text_sha256': item['text_sha256'], 'page': item['page'],
                       'reviewed_sidecar_position': source['positions'][0],
                       'reviewed_sidecar_evidence': source['evidence'],
                       'candidate_position': item['matched_current_positions'][0],
                       'status': 'draft_position_differs_requires_review'})
    report = {'status': 'draft_not_accepted', 'publication': binding['publication'],
              'binding_sha256': EXPECTED_BINDING, 'sidecar_sha256': EXPECTED_SIDECAR,
              'strata_total': len(strata), 'drafts': drafts, 'missing_strata': missing,
              'limitations': ['Selection is a draft and comparison is limited to two ECA shards.',
                              'Sidecar position differs from ECA: none is an accepted candidate sample.',
                              'A primary distribution chain and current applicability remain unverified.',
                              'Census and samples do not establish a full source or UF acceptance.']}
    out = HERE / 'sample-drafts.json'
    with out.open('x') as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write('\n')
    print(json.dumps({'drafts': len(drafts), 'missing_strata': len(missing), 'sha256': sha(out.read_bytes())}))


if __name__ == '__main__':
    main()
