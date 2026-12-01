"""Pinned PE EI in-memory preparation; not an executor or receipt entry point.

The eventual caller must authenticate its lease and mount, budget peak memory,
and preserve the resulting evidence. This module does not publish, write a
receipt, prove source completeness, or approve the draft samples.
"""
from __future__ import annotations

import json
from pathlib import Path

from mt_ei_authenticated_base import _read_verified, _MAX_MANIFEST, collect_verified_base
from pe_ei_combined_scope import DRAFT_SHA, combine_pe_ei
from pe_ei_position_update import BASE, BASE_SHA, SOURCE, apply_position_delta
from pe_ei_receipt_scope import BASE_PATH, BINDING_PATH, BINDING_SHA, DELTA_PATH, DELTA_SHA

DRAFT_PATH = 'docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/missing-hierarchy-delta-draft-v2-20261105.json'


def prepare_pinned_pe_parts(root: Path) -> dict:
    """Read the exact reviewed artifacts and prepare a draft scope in memory.

    This scans the complete pinned base, retaining every target and national
    item and every relation affected by the target. The collector checks shard
    hashes/counts and duplicate identities. Caller must independently authorize
    input pins and prevent concurrent changes to mounts and subsequent reads.
    """
    root = Path(root).resolve(strict=True)
    proposal = _read_verified(root, DELTA_PATH, DELTA_SHA, None, _MAX_MANIFEST)
    binding = _read_verified(root, BINDING_PATH, BINDING_SHA, None, _MAX_MANIFEST)
    hierarchy = _read_verified(root, DRAFT_PATH, DRAFT_SHA, None, _MAX_MANIFEST)
    base = collect_verified_base(root, BASE_PATH, BASE_SHA, BASE, target_source=SOURCE, target_uf='PE')
    updated = apply_position_delta(base['local'], proposal, expected_sha256=DELTA_SHA,
                                   base_id=BASE, base_sha256=BASE_SHA)
    target_and_br = {SOURCE, *base['national_sources']}
    sources = [s for s in base['manifest']['sources'] if s['id'] in target_and_br]
    scope = {'base_manifest_sha256': BASE_SHA, 'base_target_items': base['local'],
             'items': base['national'] + updated, 'relations': base['relations'],
             'target_source_ids': [SOURCE], 'context_source_ids': base['national_sources'],
             'sources': sources}
    return combine_pe_ei(scope, proposal, binding, hierarchy, base['all_item_ids'])
