"""Prepare PE EI source/context and relations without writing or acceptance.

The complete immutable base is read by the shared scope preparer.  This module
only prepares an in-memory candidate for a future guarded receipt.  It does not
prove national completeness, missing PE objectives or pedagogical equivalence.
"""
from __future__ import annotations
import copy
import json
from pathlib import Path
from pe_ei_position_update import SOURCE, BASE, BASE_SHA, canonical, sha, apply_position_delta
from to_ei_receipt_scope import prepare_scope

BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
EVIDENCE_ROOT = 'docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/'
DELTA_PATH = EVIDENCE_ROOT + 'position-delta-proposal.json'
DELTA_SHA = '0a396be9182dca679c6582b84b9de39b7568e2ae2a6f3dd1798014a758496ec6'
BINDING_PATH = EVIDENCE_ROOT + 'post-delta-sample-binding.json'
BINDING_SHA = 'e9b94d6760209d4d510d845f9d20d171cd28d9c417d5f7ced3b128033f450a89'
PDF_SHA = 'a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'


def bind_drafts(binding, items, source):
    if (not isinstance(binding, dict) or binding.get('publication') != BASE or binding.get('source_id') != SOURCE
        or binding.get('status') != 'virtual_drafts_not_accepted' or binding.get('pins', {}).get('position-delta-proposal.json') != DELTA_SHA
        or source.get('id') != SOURCE or source.get('sha256') != PDF_SHA or source.get('uf') != 'PE'):
        raise ValueError('sample binding identity mismatch')
    drafts = binding.get('samples')
    if not isinstance(drafts, list) or len(drafts) != 14:
        raise ValueError('expected fourteen sample drafts')
    selected = [i for i in items if i.get('source_id') == SOURCE]
    by_id = {i.get('id'): i for i in selected}
    if len(by_id) != len(selected) or None in by_id:
        raise ValueError('duplicate target item')
    seen = set(); strata = set(); output = []
    for draft in drafts:
        item = by_id.get(draft.get('item_id')) if isinstance(draft, dict) else None
        if not item or item['id'] in seen:
            raise ValueError('sample target missing or duplicate')
        page = draft.get('page'); positions = item.get('positions'); evidence = item.get('evidence')
        if (draft.get('status') != 'virtual_draft_not_accepted' or item.get('uf') != 'PE'
            or 'code' not in item or 'code' not in draft or item['code'] != draft['code']
            or type(page) is not int or page < 1 or not isinstance(item.get('text'), str)
            or sha(item['text'].encode()) != draft.get('text_sha256')
            or sha(canonical(item)) != draft.get('postimage_sha256')
            or not isinstance(positions, list) or positions != draft.get('post_positions')
            or not isinstance(evidence, list) or not any(isinstance(e, dict) and e.get('source_id') == SOURCE
                and type(e.get('page')) is int and e['page'] == page for e in evidence)):
            raise ValueError('sample record or locator mismatch')
        matching = [p for p in positions if isinstance(p, dict) and p.get('stage') == 'EI'
                    and isinstance(p.get('component'), str) and p['component']
                    and isinstance(p.get('age_group'), str) and p['age_group']]
        if len(matching) != 1:
            raise ValueError('sample position mismatch')
        position = matching[0]
        for field in ('position_evidence', 'component_heading_evidence'):
            proof = position.get(field)
            if (not isinstance(proof, dict) or proof.get('source_id') != SOURCE
                or type(proof.get('page')) is not int or proof['page'] < 1 or not proof.get('excerpt')):
                raise ValueError('position proof missing')
        if position['component_heading_evidence']['page'] != page:
            raise ValueError('component heading page mismatch')
        stratum = (position['component'], position['age_group'])
        if stratum in strata:
            raise ValueError('duplicate sample stratum')
        seen.add(item['id']); strata.add(stratum)
        output.append({'item_id': item['id'], 'source_id': SOURCE, 'uf': 'PE', 'stage': 'EI',
                       'component': position['component'], 'code': item['code'], 'page': page,
                       'artifact_sha256': PDF_SHA, 'text_sha256': draft['text_sha256'],
                       'positions': copy.deepcopy(positions), 'evidence': copy.deepcopy(evidence),
                       'status': 'draft_unaccepted_requires_documentary_gate'})
    return output


def prepare_reviewed_pe(root: Path):
    """Return PE/context/relations and 14 drafts; no files are written.

    The caller must coordinate capacity and execution. The 15th stratum and 44
    unmatched objectives stay explicitly unresolved; no receipt is produced.
    """
    root = Path(root).resolve(strict=True)
    base = (root / BASE_PATH).read_bytes(); delta = (root / DELTA_PATH).read_bytes()
    binding_bytes = (root / BINDING_PATH).read_bytes()
    if sha(delta) != DELTA_SHA or sha(binding_bytes) != BINDING_SHA:
        raise ValueError('reviewed input hash mismatch')
    binding = json.loads(binding_bytes); base_target = []
    def read_part(path):
        candidate = (root / path).resolve(strict=True)
        if not candidate.is_relative_to(root / 'data/bundles'):
            raise ValueError('unsafe shard path')
        return candidate.read_bytes()
    def transform(items, _delta, _binding):
        base_target.extend(copy.deepcopy(items))
        return apply_position_delta(items, delta, expected_sha256=DELTA_SHA, base_id=BASE, base_sha256=BASE_SHA)
    scoped = prepare_scope(base, read_part, delta, binding_bytes, expected_manifest_sha=BASE_SHA,
                           expected_base=BASE, target_source=SOURCE, transform=transform)
    source = next(s for s in scoped['sources'] if s['id'] == SOURCE)
    scoped['base_target_items'] = base_target
    scoped['sample_drafts'] = bind_drafts(binding, scoped['items'], source)
    scoped['verification_scope'] = 'source-level drafts only; no receipt, acceptance or global absence proof'
    return scoped
