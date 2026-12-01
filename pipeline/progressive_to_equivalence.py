"""Verify TO-EI samples with independently reviewed soft-hyphen corrections.

This reviewer establishes text equivalence only. The progressive gate must still
verify the documentary scope and position separately. No data is installed.
"""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
from to_soft_hyphen_proof import verify_to_soft_hyphen_package

_SHA = re.compile(r'^[a-f0-9]{64}$')
_FIELDS = ('candidate', 'binding', 'receipt', 'denominator', 'source_sidecar', 'review_a', 'review_b', 'sample_plan')
_LIMIT = 64 * 1024 * 1024


def _read(root, pin):
    if not isinstance(pin, dict) or set(pin) != {'path', 'sha256'}:
        raise ValueError('invalid input pin')
    path, expected = pin['path'], pin['sha256']
    if (not isinstance(path, str) or not path or Path(path).is_absolute()
            or not isinstance(expected, str) or not _SHA.fullmatch(expected)):
        raise ValueError('invalid input pin')
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file() or resolved.stat().st_size > _LIMIT:
        raise ValueError('input path outside workspace or too large')
    data = resolved.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('input hash mismatch')
    return data


def make_to_typographic_sample_reviewer(root):
    """Build a verifier which rehashes every pin and source PDF on each call."""
    root = Path(root).resolve()
    cached = {}

    def verify(item, source, sample):
        try:
            proof = sample.get('typographic_equivalence')
            if (sample.get('literal_text_in_page') is not False or not isinstance(proof, dict)
                    or proof.get('version') != 'reviewed-soft-hyphen-spans/1'
                    or set(proof) != {'version', *_FIELDS}
                    or source.get('id') != 'to-dct-ei' or item.get('source_id') != source['id']
                    or sample.get('source_id') != source['id'] or sample.get('uf') != 'TO'
                    or item.get('uf') != 'TO' or item.get('kind') != 'objetivo_aprendizagem'
                    or sample.get('artifact_sha256') != source.get('sha256')
                    or not isinstance(item.get('text'), str)
                    or sample.get('text_sha256') != hashlib.sha256(item['text'].encode()).hexdigest()):
                return False
            pins = {name: proof[name] for name in _FIELDS}
            pins['pdf'] = {'path': source.get('local_path'), 'sha256': source.get('sha256')}
            # Re-read, re-hash even on cache hits: a stale in-memory result cannot
            # certify bytes that have changed during the same gate invocation.
            blobs = {name: _read(root, pin) for name, pin in pins.items()}
            cache_key = json.dumps(pins, sort_keys=True, separators=(',', ':'))
            if cache_key not in cached:
                names = ('candidate', 'binding', 'receipt', 'denominator', 'source_sidecar', 'review_a', 'review_b', 'pdf')
                result = verify_to_soft_hyphen_package(
                    **{name + '_bytes': blobs[name] for name in names},
                    expected_hashes={name: pins[name]['sha256'] for name in names})
                binding = json.loads(blobs['binding'])
                proposal = json.loads(blobs['candidate'])
                plan = json.loads(blobs['sample_plan'])
                if (result.get('source_id') != source['id'] or result.get('publication') != binding.get('publication')
                        or plan.get('source_id') != source['id'] or plan.get('base_publication') != binding.get('publication')
                        or plan.get('base_manifest_sha256') != binding.get('pins', {}).get('manifest')
                        or plan.get('source_pdf_sha256') != source.get('sha256')
                        or plan.get('inputs', {}).get('delta') != pins['candidate']['sha256']
                        or proposal.get('manifest_sha256') != plan.get('base_manifest_sha256')):
                    return False
                def unique(rows, key):
                    out = {}
                    for row in rows:
                        if not isinstance(row, dict) or not isinstance(row.get(key), str) or row[key] in out:
                            raise ValueError('duplicate or invalid proof identity')
                        out[row[key]] = row
                    return out
                checked = unique(result['items'], 'item_id')
                planned = unique(plan['samples'], 'item_id')
                bound = unique([entry for field in binding['fields'] for entry in field['items']], 'id')
                if plan.get('samples_count') != len(planned):
                    return False
                cached[cache_key] = (checked, planned, bound)
            checked, planned, bound = cached[cache_key]
            item_id = item.get('id')
            old, corrected, planned_sample = bound.get(item_id), checked.get(item_id), planned.get(item_id)
            if not old or not corrected or not planned_sample:
                return False
            if (sample.get('item_id') != item_id or sample.get('code') != item.get('code')
                    or sample.get('code') != old.get('code') or sample.get('code') != planned_sample.get('code')
                    or sample.get('stage') != planned_sample.get('stage') or sample.get('stage') != 'EI'
                    or sample.get('component') != planned_sample.get('component')
                    or sample.get('page') != planned_sample.get('page')
                    or sample.get('text_sha256') != corrected.get('proposed_sha256')
                    or sample.get('text_sha256') != planned_sample.get('expected_text_sha256')
                    or item.get('positions') != old.get('positions')
                    or item.get('positions') != planned_sample.get('positions')
                    or item.get('evidence') != old.get('evidence')
                    or item.get('evidence') != planned_sample.get('source_literal_evidence')):
                return False
            positions = item.get('positions')
            return (isinstance(positions, list) and len(positions) == 1
                    and positions[0].get('stage') == sample.get('stage')
                    and positions[0].get('component') == sample.get('component')
                    and positions[0].get('age_label') == planned_sample.get('age_label')
                    and any(isinstance(e, dict) and e.get('source_id') == source['id']
                            and e.get('page') == sample.get('page') for e in item['evidence']))
        except (KeyError, TypeError, ValueError, OSError, RuntimeError, json.JSONDecodeError):
            return False
    return verify
