"""Prepare SC EI source corrections and occurrence drafts, without writing a receipt.

This performs a full authenticated base read only when explicitly invoked by a
resource-admitted caller. Occurrences and clips are evidence, not age strata or
approved documentary samples. It never changes the source inventory, receipt,
publication, or currently served data.
"""
from __future__ import annotations
import copy
import hashlib
import json
from pathlib import Path

from sc_ei_typography_delta import BASE, BASE_SHA, SOURCE, PENDING_ID, apply_patch, canonical
from to_ei_receipt_scope import prepare_scope

BASE_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
DELTA_PATH = 'docs/evidence/source-audit-sc/progressive-ei-20261105/text-delta-draft-v2.json'
DELTA_SHA = 'dddb672a16b3598b0ef6df06eca1f22b406bc8594344444e975b83ed2dc0c4a8'
BINDING_PATH = 'docs/evidence/source-audit-sc/progressive-ei-20261105/eca-occurrence-binding-v2.json'
BINDING_SHA = '0987faefbbcdb1e2b24e63eec47a11d912beffad6653dc49d828923e0f026ce9'
PDF_SHA = '21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c'


def sha(value):
    return hashlib.sha256(value).hexdigest()


def bind_occurrences(binding, items, source, delta, *, expected_source, expected_base, expected_base_sha, expected_count=180):
    """Bind each occurrence to its item and clip, preserving unresolved ages.

    Counts and matching are not a documentary census. The prior text/clip hash
    must match the original binding; for corrected items the complete resulting
    record must match the postimage in the externally authenticated delta.
    """
    if (binding.get('source_id') != expected_source or binding.get('publication') != expected_base
            or binding.get('manifest_sha256') != expected_base_sha or source.get('id') != expected_source
            or source.get('sha256') != binding.get('pdf_sha256')):
        raise ValueError('binding source or base mismatch')
    rows = binding.get('bindings')
    if (not isinstance(rows, list) or len(rows) != expected_count
            or binding.get('source_occurrences') != expected_count
            or binding.get('source_minus_candidate') != [] or binding.get('candidate_minus_source') != []):
        raise ValueError('occurrence inventory incomplete')
    patch_rows = delta.get('patch')
    if not isinstance(patch_rows, list): raise ValueError('invalid delta')
    patches = {p.get('item_id'): p for p in patch_rows if isinstance(p, dict)}
    if len(patches) != len(patch_rows) or None in patches: raise ValueError('duplicate delta target')
    targets = [i for i in items if i.get('source_id') == expected_source]
    byid = {i.get('id'): i for i in targets}
    if len(byid) != len(targets) or None in byid: raise ValueError('duplicate target item')
    result = []; seen = set()
    for row in rows:
        if not isinstance(row, dict): raise ValueError('invalid occurrence')
        item_id = row.get('id'); item = byid.get(item_id); page = row.get('page'); clips = row.get('clips')
        if (not item or item_id in seen or item.get('uf') != source.get('uf') or item.get('code') != row.get('code')
                or type(page) is not int or page < 1 or item.get('positions') != row.get('positions')
                or not isinstance(clips, list) or len(clips) != 1 or not isinstance(clips[0], dict)
                or not isinstance(item.get('text'), str) or not isinstance(item.get('evidence'), list)):
            raise ValueError('occurrence item mismatch')
        clip = clips[0]; patch = patches.get(item_id)
        original_text = patch.get('before_text') if patch else item['text']
        if (not isinstance(original_text, str) or sha(original_text.encode()) != clip.get('text_sha256')
                or clip.get('excerpt_sha256') != clip.get('text_sha256')):
            raise ValueError('occurrence text binding mismatch')
        if patch and (sha(canonical(item)) != patch.get('postimage_sha256') or item['text'] != patch.get('after_text')):
            raise ValueError('occurrence postimage mismatch')
        evidence = [e for e in item['evidence'] if isinstance(e, dict) and e.get('source_id') == expected_source
                    and type(e.get('page')) is int and e['page'] == page and e.get('bbox') == clip.get('bbox')
                    and e.get('excerpt') == item['text']]
        if len(evidence) != 1: raise ValueError('occurrence locator mismatch')
        result.append({'item_id': item_id, 'source_id': expected_source, 'uf': item['uf'],
                       'code': item.get('code'), 'page': page, 'artifact_sha256': source['sha256'],
                       'text_sha256': sha(item['text'].encode()), 'positions': copy.deepcopy(item['positions']),
                       'evidence': copy.deepcopy(evidence), 'source_clip_draft': copy.deepcopy(clip),
                       'status': ('pending_glyph_review' if item_id == PENDING_ID else
                                  'draft_unaccepted_requires_documentary_gate')})
        seen.add(item_id)
    return result


def prepare_reviewed_sc(root: Path):
    """Authenticate the national base and prepare SC, BR and affected relations.

    This operation reads all base shards. Call only under the project storage
    policy with a prior resource/retention record and exclusive heavy-operation
    coordination. It emits no files and is not a receipt or approval.
    """
    root = Path(root).resolve(strict=True)
    base = (root / BASE_PATH).read_bytes()
    delta_bytes = (root / DELTA_PATH).read_bytes()
    binding_bytes = (root / BINDING_PATH).read_bytes()
    if sha(delta_bytes) != DELTA_SHA or sha(binding_bytes) != BINDING_SHA:
        raise ValueError('reviewed input hash mismatch')
    delta = json.loads(delta_bytes); binding = json.loads(binding_bytes)
    def read_part(path):
        candidate = (root / path).resolve(strict=True)
        if not candidate.is_relative_to(root / 'data/bundles'): raise ValueError('unsafe shard path')
        return candidate.read_bytes()
    def transform(items, _delta, _binding):
        return apply_patch(items, delta_bytes, expected_sha256=DELTA_SHA, base_id=BASE, base_sha256=BASE_SHA)
    scoped = prepare_scope(base, read_part, delta_bytes, binding_bytes,
                           expected_manifest_sha=BASE_SHA, expected_base=BASE,
                           target_source=SOURCE, transform=transform)
    source = next(s for s in scoped['sources'] if s['id'] == SOURCE)
    if source.get('sha256') != PDF_SHA: raise ValueError('source PDF hash mismatch')
    scoped['occurrence_drafts'] = bind_occurrences(binding, scoped['items'], source, delta,
        expected_source=SOURCE, expected_base=BASE, expected_base_sha=BASE_SHA)
    scoped['verification_scope'] = ('source-level draft only; exact affected base relations selected; '
        'ages, component conflicts, independent census, metadata, receipt and gate acceptance remain pending')
    return scoped
