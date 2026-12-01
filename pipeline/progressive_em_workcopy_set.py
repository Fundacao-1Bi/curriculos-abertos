"""Strict per-source workcopy registry for the progressive-em gate opt-in /3.

The registry is intentionally small: it validates a closed set manifest, then
delegates each PDF proof to the existing FD-backed /2 loader. It never resolves
or falls back to a protected/local PDF path.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from progressive_em_workcopy import (load_verified_workcopy, runtime_pin,
                                     _read_at, _json_bytes)


SET_SCHEMA = 'curriculos/progressive-em-source-workcopy-set/3'
MAX_SET_BYTES = 1024 * 1024
_RUN_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,99}')

# Closed fingerprint of the progressive-em evaluation path and its callback
# implementations. Keep the legacy /2 runtime_pin unchanged.
GATE_RUNTIME_MODULES = (
    'pipeline/source_pdf_workspace.py',
    'pipeline/progressive_em_workcopy.py',
    'pipeline/progressive_em_workcopy_set.py',
    'pipeline/progressive_em_canonical.py',
    'pipeline/progressive_em_page_transcription.py',
    'pipeline/progressive_census.py',
    'pipeline/progressive_delivery.py',
    'pipeline/progressive_ocr.py',
    'pipeline/progressive_literal_text.py',
    'pipeline/progressive_official_attestation.py',
    'pipeline/progressive_dependencies.py',
    'pipeline/progressive_typographic_equivalence.py',
    'pipeline/progressive_ei_typographic_equivalence.py',
    'pipeline/progressive_to_equivalence.py',
    'pipeline/progressive_uncoded_competency_wrap.py',
    'pipeline/progressive_to_position.py',
    'pipeline/progressive_literal_attestation.py',
    'pipeline/progressive_horizontal_typographic_equivalence.py',
    'pipeline/progressive_em_scope.py',
    'pipeline/se_em_sample_attestation.py',
    'pipeline/se_em_language_scope_alias.py',
    'pipeline/rr_ei_scope_alias.py',
    'pipeline/progressive_inventory_overlay.py',
    'pipeline/release_check.py',
    'pipeline/ingest.py',
    'pipeline/validate_artifact.py',
    'pipeline/documentary_roles.py',
    'pipeline/distribution.py',
    'pipeline/reconciliation.py',
    # Transitive helpers referenced by the callback and validation modules
    # above (including optional profile branches).
    'pipeline/am_ocr_grid.py',
    'pipeline/am_positions.py',
    'pipeline/br_primary_evidence.py',
    'pipeline/correspondence.py',
    'pipeline/document_roles.py',
    'pipeline/es_ei_rows.py',
    'pipeline/es_geometry.py',
    'pipeline/fgb_visual_boundary.py',
    'pipeline/geometry.py',
    'pipeline/ingestion_context.py',
    'pipeline/ms_glyphs.py',
    'pipeline/native_glyphs.py',
    'pipeline/ne_geometry.py',
    'pipeline/ocr.py',
    'pipeline/position_evidence.py',
    'pipeline/rs_ms_geometry.py',
    'pipeline/runtime.py',
    'pipeline/to_soft_hyphen_proof.py',
    'pipeline/typographic_span_proof.py',
)


def gate_runtime_pin(root):
    """Hash every gate and callback module used under progressive-em."""
    import pymupdf
    import sys
    root = Path(root).resolve()
    modules = {}
    for relative in GATE_RUNTIME_MODULES:
        raw, _ = _read_at(root, relative, max_bytes=16 * 1024 * 1024)
        modules[relative] = hashlib.sha256(raw).hexdigest()
    return {'python_implementation': sys.implementation.name,
            'python_version': sys.version.split()[0],
            'pymupdf_version': getattr(pymupdf, 'VersionBind', None),
            'module_sha256': modules}


def render_workcopy_set(root, *, manifest_path, manifest_sha256, publication,
                        gate_runtime, proof_refs):
    """Render canonical /3 set bytes from already-pinned per-source proofs."""
    if not isinstance(proof_refs, dict) or not proof_refs:
        raise ValueError('Workcopy set requires at least one source proof')
    rows = []
    for source_id in sorted(proof_refs):
        proof = proof_refs[source_id]
        if (not isinstance(source_id, str) or not source_id
                or not isinstance(proof, dict) or set(proof) != {'path', 'sha256'}
                or not isinstance(proof.get('path'), str)
                or re.fullmatch(r'[0-9a-f]{64}', str(proof.get('sha256'))) is None):
            raise ValueError('Workcopy set source proof reference is malformed')
        rows.append({'source_id': source_id, 'proof': dict(proof)})
    root = Path(root).resolve()
    module_bytes, _ = _read_at(root, 'pipeline/progressive_em_workcopy_set.py',
                               max_bytes=MAX_SET_BYTES)
    value = {'schema': SET_SCHEMA, 'profile': 'progressive-em',
             'manifest': {'path': manifest_path, 'sha256': manifest_sha256,
                          'publication': publication},
             'gate_runtime': gate_runtime,
             'registry_sha256': hashlib.sha256(module_bytes).hexdigest(),
             'sources': rows}
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':')).encode('utf8')


class VerifiedWorkcopyRegistry:
    def __init__(self, root, set_ref, *, manifest_path, manifest_sha256,
                 publication, sources, required_source_ids, expected_gate_runtime=None,
                 expected_owner_uid=None, opener=None):
        self.root = Path(root).resolve()
        self.manifest_path = str(manifest_path)
        self.manifest_sha256 = manifest_sha256
        self.publication = publication
        self.expected_gate_runtime = expected_gate_runtime or gate_runtime_pin(self.root)
        self.expected_owner_uid = expected_owner_uid
        self.opener = opener
        self._opened = {}
        if not isinstance(set_ref, dict) or set(set_ref) != {'path', 'sha256'}:
            raise ValueError('Malformed progressive-em workcopy set reference')
        set_parts = Path(set_ref['path']).parts if isinstance(set_ref.get('path'), str) else ()
        if (len(set_parts) != 4 or set_parts[:2] != ('var', 'jobs')
                or _RUN_ID.fullmatch(set_parts[2]) is None
                or set_parts[3] != 'source-workcopy-set.json'):
            raise ValueError('Workcopy set path must be var/jobs/<run-id>/source-workcopy-set.json')
        raw, _ = _read_at(self.root, set_ref['path'], expected_sha256=set_ref['sha256'],
                          max_bytes=MAX_SET_BYTES)
        value = _json_bytes(raw, 'progressive-em workcopy set')
        if (not isinstance(value, dict) or set(value) !=
                {'schema', 'profile', 'manifest', 'gate_runtime', 'registry_sha256', 'sources'}
                or value.get('schema') != SET_SCHEMA or value.get('profile') != 'progressive-em'):
            raise ValueError('Malformed progressive-em workcopy set /3')
        expected_manifest = {'path': self.manifest_path, 'sha256': manifest_sha256,
                             'publication': publication}
        registry_bytes, _ = _read_at(self.root, 'pipeline/progressive_em_workcopy_set.py',
                                     max_bytes=MAX_SET_BYTES)
        registry_sha = hashlib.sha256(registry_bytes).hexdigest()
        if (value.get('manifest') != expected_manifest or value.get('gate_runtime') != self.expected_gate_runtime
                or value.get('registry_sha256') != registry_sha):
            raise ValueError('Workcopy set does not bind exact manifest/publication/runtime')
        if not isinstance(sources, list) or any(not isinstance(row, dict) for row in sources):
            raise ValueError('Candidate source list is malformed')
        source_map = {row.get('id'): row for row in sources}
        if len(source_map) != len(sources) or None in source_map:
            raise ValueError('Candidate source IDs are missing or duplicated')
        expected_ids = sorted(set(required_source_ids))
        if len(expected_ids) != len(required_source_ids) or any(sid not in source_map for sid in expected_ids):
            raise ValueError('Required workcopy source set is malformed or absent from candidate')
        rows = value.get('sources')
        if (not isinstance(rows, list) or any(not isinstance(row, dict) or set(row) != {'source_id', 'proof'}
                                              for row in rows)):
            raise ValueError('Workcopy set source entries are malformed')
        ids = [row.get('source_id') for row in rows]
        if ids != sorted(ids) or len(ids) != len(set(ids)) or ids != expected_ids:
            raise ValueError('Workcopy set must exactly cover the derived source set in sorted order')
        for row in rows:
            if (not isinstance(row['proof'], dict) or set(row['proof']) != {'path', 'sha256'}
                    or not isinstance(row['proof'].get('path'), str)
                    or not isinstance(row['proof'].get('sha256'), str)
                    or re.fullmatch(r'[0-9a-f]{64}', row['proof']['sha256']) is None):
                raise ValueError('Workcopy set proof reference is malformed')
        self._refs = {row['source_id']: row['proof'] for row in rows}
        self._source_map = source_map
        self.ref = {'path': set_ref['path'], 'sha256': hashlib.sha256(raw).hexdigest()}
        self._close_callback = None

    def bind_cleanup(self, callback):
        """Register already-opened and future documents with an ExitStack."""
        if not callable(callback):
            raise ValueError('Workcopy cleanup callback must be callable')
        if self._close_callback is not None:
            raise ValueError('Workcopy registry cleanup can only be bound once')
        self._close_callback = callback
        for workcopy in self._opened.values():
            callback(workcopy.close)

    def verify_source(self, source):
        """Read/validate one copy for pre-callback identity checks, then close it."""
        if self._close_callback is not None:
            workcopy = self.workcopy_for(source)
            return self.root / workcopy.proof['workcopy']['path']
        workcopy = self.workcopy_for(source)
        path = self.root / workcopy.proof['workcopy']['path']
        self._opened.pop(source['id'], None)
        workcopy.close()
        return path

    @property
    def source_ids(self):
        return tuple(self._refs)

    def proof_ref_for(self, source_id):
        if source_id not in self._refs:
            raise ValueError('PDF source is outside the pinned workcopy set; fallback is disabled')
        return dict(self._refs[source_id])

    def workcopy_for(self, source):
        source_id = source.get('id') if isinstance(source, dict) else None
        if source_id not in self._refs:
            raise ValueError('PDF source is outside the pinned workcopy set; fallback is disabled')
        pinned_source = self._source_map[source_id]
        if source != pinned_source:
            raise ValueError('Current PDF source differs from workcopy-set manifest source')
        if source_id not in self._opened:
            workcopy = load_verified_workcopy(
                self.root, self._refs[source_id], manifest_path=self.manifest_path,
                manifest_sha256=self.manifest_sha256, source=pinned_source,
                expected_owner_uid=self.expected_owner_uid,
                # Never treat proof.runtime as its own trust anchor. The /3
                # registry and proof payload are revalidated under today's
                # strict /2 runtime contract; old-runtime proofs fail closed.
                expected_runtime=runtime_pin(self.root), opener=self.opener)
            self._opened[source_id] = workcopy
            if self._close_callback is not None:
                self._close_callback(workcopy.close)
        return self._opened[source_id]

    def document_for(self, source):
        return self.workcopy_for(source).document

    def bytes_for(self, source):
        return self.workcopy_for(source).data

    def close(self):
        opened, self._opened = list(self._opened.values()), {}
        for workcopy in reversed(opened):
            workcopy.close()

    def __enter__(self):
        return self

    def __exit__(self, _type, _value, _traceback):
        self.close()
