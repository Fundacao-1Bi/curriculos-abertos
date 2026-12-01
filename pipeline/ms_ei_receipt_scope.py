"""Prepare a conservative MS source-update scope, without writing or promotion.

The national manifest, all its parts, position delta, and sample inventory are
bound to reviewed hashes.  Actual receipt metadata, sample attestations, schema,
lease, budget, writer and transactional successor are separate obligations.
"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from ms_ei_position_update import BASE, BASE_SHA, SOURCE, apply_position_delta
from to_ei_receipt_scope import prepare_scope

BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
DELTA_PATH = 'docs/evidence/source-audit-ms-ei/progressive-20261105/position-delta-proposal.json'
DELTA_SHA = '95743df01cf3cda163157772a14c8a47d2498511e6a879cbc92514aafbfb6091'
BINDING_PATH = 'docs/evidence/source-audit-ms-ei/progressive-20261105/eca-census-sample-binding-v2.json'
BINDING_SHA = 'f017d4f7265582e40d1f6ea4dd1b4adcbb63c2559725afdc2cabd7283ec7dbc6'
PDF_SHA = '176d738032cba747e02e1ce2c73bb1a7e8d2d0e1d7f875340a2215e599e37271'

# Preserve the printed header separately from the searchable group. The
# product compares age_group and age_label by normalized equality; storing only
# the entire header prevents searches for the ordinary group name from matching.
AGE_GROUPS = {
    'BEBÊS (ZERO A 1 ANO E 6 MESES)': 'Bebês',
    'CRIANÇAS BEM PEQUENAS (1 ANO E 7 MESES A 3 ANOS E 11 MESES)': 'Crianças bem pequenas',
    'CRIANÇAS PEQUENAS (4 ANOS A 5 ANOS E 11 MESES)': 'Crianças pequenas',
}


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def normalize_reviewed_age_groups(items, delta):
    """Adapt exactly the reviewed MS positions without changing the delta.

    This does not approve the proposed positions or infer month intervals.
    It requires every full reviewed post-position and original header evidence;
    every non-target record and all other fields remain byte-equivalent as
    parsed JSON. Draft samples must be bound after this transformation.
    """
    patches = delta.get('patch') if isinstance(delta, dict) else None
    if (not isinstance(patches, list) or len(patches) != 162
            or delta.get('source_id') != SOURCE or delta.get('count') != 162):
        raise ValueError('reviewed age patch inventory mismatch')
    by_id = {}
    for patch in patches:
        item_id = patch.get('item_id') if isinstance(patch, dict) else None
        if not isinstance(item_id, str) or not item_id or item_id in by_id:
            raise ValueError('reviewed age patch id invalid or duplicate')
        by_id[item_id] = patch
    out = copy.deepcopy(items)
    seen = set()
    for item in out:
        item_id = item.get('id') if isinstance(item, dict) else None
        if item_id not in by_id:
            continue
        patch = by_id[item_id]
        if item_id in seen or item.get('source_id') != SOURCE:
            raise ValueError('reviewed age target duplicate or wrong source')
        positions = item.get('positions')
        if positions != patch.get('after_positions') or not isinstance(positions, list) or len(positions) != 1:
            raise ValueError('reviewed age position drift')
        position = positions[0]
        header = position.get('age_group')
        evidence = position.get('position_evidence')
        if (header not in AGE_GROUPS or 'age_label' in position
                or not isinstance(evidence, dict) or evidence.get('source_id') != SOURCE
                or evidence.get('excerpt') != header or evidence.get('page') != patch.get('evidence_page')):
            raise ValueError('reviewed age header or evidence mismatch')
        position['age_group'] = AGE_GROUPS[header]
        position['age_label'] = header
        seen.add(item_id)
    if seen != set(by_id):
        raise ValueError('reviewed age target missing')
    return out


def bind_sample_drafts(binding, items, source, *, expected_source, expected_base, expected_base_sha):
    """Bind proposed samples to exact updated records; no documentary acceptance.

    These drafts retain their original clip evidence and are not declared
    literal or approved. Position/evidence objects come from the transformed
    record; PDF review and the progressive gate must independently verify them.
    """
    if (binding.get('publication') != expected_base or binding.get('source_id') != expected_source
        or binding.get('inputs', {}).get('bundle', {}).get('sha256') != expected_base_sha
        or binding.get('inputs', {}).get('pdf', {}).get('sha256') != source.get('sha256')):
        raise ValueError('sample inventory identity mismatch')
    drafts = binding.get('sample_drafts')
    if not isinstance(drafts, list) or len(drafts) != 15:
        raise ValueError('expected fifteen sample drafts')
    selected = [i for i in items if i.get('source_id') == expected_source]
    by_id = {i.get('id'): i for i in selected}
    if len(by_id) != len(selected) or None in by_id:
        raise ValueError('duplicate target items')
    seen = set(); strata = set(); result = []
    for draft in drafts:
        item = by_id.get(draft.get('item_id')) if isinstance(draft, dict) else None
        if not item or item['id'] in seen:
            raise ValueError('sample target missing or duplicate')
        page = draft.get('page'); component = draft.get('component_in_eca'); age = draft.get('age_header')
        positions = item.get('positions'); evidence = item.get('evidence')
        if (item.get('uf') != source.get('uf') or draft.get('stored_code') != item.get('code')
            or not isinstance(item.get('text'), str) or _sha(item['text'].encode()) != draft.get('text_sha256')
            or type(page) is not int or page < 1 or not isinstance(component, list) or len(component) != 1
            or not isinstance(component[0], str) or not isinstance(age, str) or not age
            or not isinstance(positions, list) or not isinstance(evidence, list)
            or not any(isinstance(e, dict) and e.get('source_id') == expected_source
                       and type(e.get('page')) is int and e['page'] == page for e in evidence)):
            raise ValueError('sample item or locator mismatch')
        matches = [p for p in positions if isinstance(p, dict) and p.get('stage') == 'EI'
                   and p.get('component') == component[0]
                   and (p.get('age_label') == age and p.get('age_group') == AGE_GROUPS.get(age)
                        if age in AGE_GROUPS else p.get('age_group') == age)]
        if len(matches) != 1:
            raise ValueError('sample position mismatch')
        proof = matches[0].get('position_evidence')
        if (not isinstance(proof, dict) or proof.get('source_id') != expected_source
            or type(proof.get('page')) is not int or proof.get('page') != page
            or proof.get('section') != draft.get('field_heading')
            or proof.get('excerpt') != age):
            raise ValueError('sample position evidence mismatch')
        key = (component[0], age)
        if key in strata:
            raise ValueError('duplicate sample stratum')
        seen.add(item['id']); strata.add(key)
        result.append({'item_id': item['id'], 'source_id': expected_source, 'uf': item['uf'],
                       'stage': 'EI', 'component': component[0], 'code': item.get('code'),
                       'page': page, 'artifact_sha256': source['sha256'],
                       'text_sha256': draft['text_sha256'], 'positions': copy.deepcopy(positions),
                       'evidence': copy.deepcopy(evidence), 'documentary_clip_draft': copy.deepcopy(draft),
                       'status': 'draft_unaccepted_requires_documentary_gate'})
    if len(strata) != 15:
        raise ValueError('sample stratum count mismatch')
    return result


def prepare_reviewed_ms(root: Path):
    """Prepare source/context/relations and samples against the immutable ECA.

    No on-disk artifacts are produced. This is intentionally not an executor
    or a way to bypass a refused QA. The caller must enforce resource policy.
    """
    root = Path(root).resolve(strict=True)
    base_bytes = (root / BASE_PATH).read_bytes()
    delta_bytes = (root / DELTA_PATH).read_bytes()
    binding_bytes = (root / BINDING_PATH).read_bytes()
    if _sha(delta_bytes) != DELTA_SHA or _sha(binding_bytes) != BINDING_SHA:
        raise ValueError('reviewed input hash mismatch')
    binding = json.loads(binding_bytes)
    def read_part(path):
        candidate = (root / path).resolve(strict=True)
        if not candidate.is_relative_to(root / 'data/bundles'):
            raise ValueError('unsafe shard path')
        return candidate.read_bytes()
    base_target_items = []
    def transform(items, _delta, _binding):
        # Preserve the authenticated preimage for selective carry-forward of
        # existing samples. Do not infer it by reversing the proposed delta.
        base_target_items.extend(copy.deepcopy(items))
        updated = apply_position_delta(items, delta_bytes, expected_sha256=DELTA_SHA,
                                       base_id=BASE, base_sha256=BASE_SHA)
        return normalize_reviewed_age_groups(updated, json.loads(delta_bytes))
    scoped = prepare_scope(base_bytes, read_part, delta_bytes, binding_bytes,
                           expected_manifest_sha=BASE_SHA, expected_base=BASE,
                           target_source=SOURCE, transform=transform)
    source = next(s for s in scoped['sources'] if s['id'] == SOURCE)
    scoped['base_target_items'] = base_target_items
    if source.get('sha256') != PDF_SHA:
        raise ValueError('source PDF hash mismatch')
    scoped['sample_drafts'] = bind_sample_drafts(binding, scoped['items'], source,
                                                expected_source=SOURCE, expected_base=BASE,
                                                expected_base_sha=BASE_SHA)
    scoped['verification_scope'] = 'source-level draft only; relations selected from authenticated base; no receipt or gate acceptance'
    return scoped
