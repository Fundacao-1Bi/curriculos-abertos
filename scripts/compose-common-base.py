#!/usr/bin/env python3
"""Compose reviewed source deltas onto a pinned immutable bundle, without a DB.

Default is a complete read-only preflight. --execute additionally requires a
pinned retention record and writes one private manifest plus changed shards.
No receipt, publication/default transition or documentary acceptance is created.
The caller must coordinate exclusivity, budget and review under storage-policy.
"""
from __future__ import annotations

import argparse
import copy
from collections import Counter
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
from decimal import Decimal

MAX_RECORD = 8 * 1024 * 1024
MAX_PART = 20 * 1024 * 1024
MAX_RECORDS = 5000
DERIVED = {'id', 'format', 'parts', 'content_identity', 'item_count', 'relation_count', 'source_count'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('Duplicate JSON key: ' + key)
        out[key] = value
    return out


def parse(data):
    return json.loads(data, parse_float=Decimal, object_pairs_hook=_pairs,
                      parse_constant=lambda v: (_ for _ in ()).throw(ValueError('Nonfinite JSON number')))


def canonical(value):
    """Exact deterministic JSON encoding, without bool/number or float coercion."""
    if value is None:
        return b'null'
    if type(value) is bool:
        return b'true' if value else b'false'
    if type(value) is int:
        return str(value).encode()
    if isinstance(value, Decimal):
        if not value.is_finite() or abs(value.as_tuple().exponent) > 10000 or (value and abs(value.adjusted()) > 10000):
            raise ValueError('Invalid decimal')
        return format(value, 'f').encode()
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if isinstance(value, list):
        return b'[' + b','.join(canonical(v) for v in value) + b']'
    if isinstance(value, dict) and all(isinstance(k, str) for k in value):
        return b'{' + b','.join(canonical(k) + b':' + canonical(value[k]) for k in sorted(value)) + b'}'
    raise ValueError('Not an exact JSON value: ' + type(value).__name__)


def same(left, right):
    """Compare JSON values with Decimal precision; booleans remain distinct."""
    if isinstance(left, float) or isinstance(right, float):
        return False
    if type(left) is bool or type(right) is bool:
        return type(left) is bool and type(right) is bool and left == right
    if isinstance(left, (int, Decimal)) or isinstance(right, (int, Decimal)):
        return (isinstance(left, (int, Decimal)) and isinstance(right, (int, Decimal))
                and Decimal(left) == Decimal(right))
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def has_nul(value):
    if isinstance(value, str):
        return '\x00' in value
    if isinstance(value, list):
        return any(has_nul(v) for v in value)
    if isinstance(value, dict):
        return any(has_nul(k) or has_nul(v) for k, v in value.items())
    return False


SE_CN_CANONICAL_TARGET_IDS = {
    'ca:se-curriculo-em:2bcf5ccdca6991349727',
    'ca:se-curriculo-em:b392367483e55961f3c1',
}
GO_COMBINED_CANONICAL_TARGET_ID = 'ca:go-dcgoem-portal-atual:06c4e5c15498253e4d6d'
GO_COMBINED_SOURCE_ID = 'go-dcgoem-portal-atual'
RS_COMBINED_CENSUS_SOURCE_ID = 'rs-rcg-em'


def _canonical_marker_delta(before, after):
    def values(rows):
        result = Counter()
        for row in rows:
            if isinstance(row, dict) and 'canonical_bncc_reuse' in row:
                result[(row.get('item_id'), row.get('source_id'), canonical(row['canonical_bncc_reuse']))] += 1
        return result
    left, right = values(before), values(after)
    return list((left - right).elements()) + list((right - left).elements())


def classify_progressive_em_operation(plan, before_samples, after_samples):
    """Classify the complete sensitive plan delta; unsupported scopes fail closed."""
    if not isinstance(plan, dict):
        raise ValueError('Composer plan must be an object')
    delta = _canonical_marker_delta(before_samples, after_samples)
    delta_scopes = []
    for item, source, _ in delta:
        is_se = source == 'se-curriculo-em' or item in SE_CN_CANONICAL_TARGET_IDS
        is_go = source == GO_COMBINED_SOURCE_ID or item == GO_COMBINED_CANONICAL_TARGET_ID
        delta_scopes.append((is_se, is_go))
    changed_se = any(is_se for is_se, _ in delta_scopes)
    changed_go = any(is_go for _, is_go in delta_scopes)
    changed_other = any(not is_se and not is_go for is_se, is_go in delta_scopes)
    overlapping_scope = any(is_se and is_go for is_se, is_go in delta_scopes)
    metadata = plan.get('source_metadata', [])
    sample_sources = [row.get('source_id') for row in plan.get('sample_replacements', [])
                      if isinstance(row, dict)]
    metadata_sources = [row.get('source_id') for row in metadata if isinstance(row, dict)]
    go_declared = GO_COMBINED_SOURCE_ID in sample_sources or changed_go
    rs_declared = RS_COMBINED_CENSUS_SOURCE_ID in metadata_sources
    se_declared = ('se-curriculo-em' in sample_sources or changed_se
                   or 'se-curriculo-em' in metadata_sources)
    has_other_operations = any(plan.get(key) for key in (
        'source_replacements', 'relation_replacements', 'coverage_replacements',
        'reconciliation_replacements'))
    exact_go_shape = (
        metadata_sources == [RS_COMBINED_CENSUS_SOURCE_ID]
        and sample_sources == [GO_COMBINED_SOURCE_ID]
        and not has_other_operations
    )
    if exact_go_shape and not se_declared and not changed_other and not overlapping_scope:
        return 'go_combined_v3'
    if (se_declared and not go_declared and not rs_declared and not changed_other
            and not metadata_sources and sample_sources in ([], ['se-curriculo-em'])
            and not has_other_operations):
        if se_canonical_sample_delta_requires_entry(before_samples, after_samples):
            return 'se_cn_v1'
    if se_declared and (go_declared or rs_declared or changed_other):
        return 'mixed'
    if go_declared or rs_declared or changed_other or metadata_sources:
        return 'unknown'
    return 'none'


def se_canonical_sample_delta_requires_entry(before, after):
    """Detect the sensitive metadata delta without collapsing duplicate IDs.

    The check is independent of profile labels so changing a plan's profile
    cannot bypass the operation fence. Duplicate rows for either pinned CN
    target are rejected for every profile before a dict/index can hide them.
    Other legacy sample changes remain on their existing path.
    """
    if not isinstance(before, list) or not isinstance(after, list):
        raise ValueError('Sample collections must be arrays')
    def canonical_values(rows):
        values = []
        for sample in rows:
            if not isinstance(sample, dict):
                continue
            if 'canonical_bncc_reuse' not in sample:
                continue
            payload = canonical(sample['canonical_bncc_reuse'])
            values.append((sample.get('item_id'), sample.get('source_id'), payload))
        # Preserve duplicate multiplicity while treating harmless sample
        # ordering changes as equivalent. A dict would hide duplicate IDs.
        return Counter(values)

    before_values = canonical_values(before)
    after_values = canonical_values(after)
    if before_values == after_values:
        return False

    for rows, label in ((before, 'base'), (after, 'proposed')):
        relevant = [row for row in rows if isinstance(row, dict) and
                    (row.get('source_id') == 'se-curriculo-em' or
                     row.get('item_id') in SE_CN_CANONICAL_TARGET_IDS)]
        ids = [row.get('item_id') for row in relevant]
        if any(not isinstance(ident, str) or not ident for ident in ids):
            raise ValueError('Missing SE sample item_id in ' + label)
        counts = Counter(ids)
        if any(count > 1 for count in counts.values()):
            raise ValueError('Duplicate relevant SE sample item_id in ' + label)
    return True


def _hash_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


class Composer:
    def __init__(self, root, plan_path):
        self.root = Path(root).resolve(strict=True)
        self.inputs = {}
        self.composer_sha = _hash_file(Path(__file__))
        self.plan_path = self.path(str(plan_path))
        raw = self.plan_path.read_bytes()
        self.plan_sha = sha(raw)
        self.inputs[str(self.plan_path.relative_to(self.root))] = self.plan_sha
        self.plan = parse(raw)
        if self.plan.get('version') != 1:
            raise ValueError('Plan version must be 1')
        self.base_path, raw = self.pinned(self.plan['base'])
        self.base_sha = sha(raw)
        self.base = parse(raw)
        if self.base.get('format') != 'curriculos-abertos/sharded-v1':
            raise ValueError('A sharded base is required')
        self.output_dir = self.path(self.plan['output_directory'], exists=False)
        bundles = (self.root / 'data/bundles').resolve(strict=True)
        if not self.output_dir.is_relative_to(bundles) or self.output_dir == bundles:
            raise ValueError('Output must be a new directory below data/bundles')
        if self.output_dir.exists():
            raise ValueError('Immutable output directory already exists')
        if not self.output_dir.parent.is_dir():
            raise ValueError('Output parent must already exist')
        self.ancestors = []
        for pin in self.plan.get('ancestors', []):
            path, value = self.pinned(pin)
            meta = parse(value)
            self.ancestors.append({'path': str(path.relative_to(self.root)), 'sha256': sha(value), 'publication': meta.get('id')})
        for pin in self.plan.get('ancillary_inputs', []):
            self.pinned(pin)
        self.schema = self._schemas()
        self.old_sources = self.unique(self.base.get('sources', []), 'source')
        self.sources = copy.deepcopy(self.old_sources)
        self.metadata_changes = []
        for entry in self.plan.get('source_metadata', []):
            sid = entry['source_id']
            if sid not in self.sources or any(c['source_id'] == sid for c in self.metadata_changes):
                raise ValueError('Unknown or duplicate metadata source: ' + sid)
            if sha(canonical(self.old_sources[sid])) != entry['preimage_sha256']:
                raise ValueError('Source metadata preimage mismatch: ' + sid)
            _, value = self.pinned({'path': entry['value_path'], 'sha256': entry['value_sha256']})
            new = parse(value)
            if new.get('id') != sid or new.get('uf') != self.old_sources[sid].get('uf'):
                raise ValueError('Source identity/UF must be preserved: ' + sid)
            self.schema['Source'].validate(new)
            self.sources[sid] = new
            self.metadata_changes.append({'source_id': sid, 'before_sha256': entry['preimage_sha256'], 'after_sha256': sha(canonical(new))})
        for source in self.sources.values():
            self.schema['Source'].validate(source)
            if has_nul(source):
                raise ValueError('NUL in source metadata')
        self.replacements = {}
        self.replacement_lines = {}
        self.source_entries = {}
        for entry in self.plan.get('source_replacements', []):
            sid = entry['source_id']
            if sid not in self.old_sources or sid in self.replacements:
                raise ValueError('Unknown/duplicate replacement source: ' + sid)
            if self.old_sources[sid].get('uf') == 'BR':
                raise ValueError('National source update requires explicit global dependency revalidation')
            records, lines = self.records(entry)
            if not records:
                raise ValueError('Whole-source deletion is not supported')
            if any(r.get('source_id') != sid for r in records):
                raise ValueError('Replacement contains foreign source: ' + sid)
            self.unique(records, 'replacement item')
            for record in records:
                self.schema['Learning'].validate(record)
                self.validate_item(record)
            if type(entry.get('expected_before_count')) is not int or entry['expected_before_count'] < 0:
                raise ValueError('Exact before count is required: ' + sid)
            if not self.valid_hash(entry.get('expected_before_jsonl_sha256')):
                raise ValueError('Exact before JSONL checksum is required: ' + sid)
            self.source_entries[sid] = entry
            self.replacements[sid] = records
            self.replacement_lines[sid] = lines
        self.relation_entries = []
        seen = set()
        for index, entry in enumerate(self.plan.get('relation_replacements', [])):
            scope = self.scope(entry)
            if seen & scope:
                raise ValueError('Overlapping relation replacement scopes')
            seen |= scope
            records, lines = self.records(entry)
            self.unique(records, 'replacement relation')
            for record in records:
                self.schema['Relation'].validate(record)
            if type(entry.get('expected_before_count')) is not int or not self.valid_hash(entry.get('expected_before_jsonl_sha256')):
                raise ValueError('Exact relation preimage count/hash required')
            self.relation_entries.append({'scope': scope, 'entry': entry, 'records': records, 'lines': lines, 'index': index})
        self.target_sources = set(self.replacements)
        self.metadata = self.prepare_metadata()
        self.operation_kind = classify_progressive_em_operation(
            self.plan, self.base.get('verification', {}).get('samples', []),
            self.metadata.get('verification', {}).get('samples', []))
        self.requires_se_cn_operation_entry = self.operation_kind == 'se_cn_v1'
        self.preflight_result = None

    @staticmethod
    def valid_hash(value):
        return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)

    def path(self, relative, exists=True):
        p = Path(relative)
        if p.is_absolute():
            target = p.resolve(strict=exists)
        else:
            target = (self.root / p).resolve(strict=exists)
        if not target.is_relative_to(self.root) or target == self.root:
            raise ValueError('Path escapes workspace')
        return target

    def pinned(self, entry):
        path = self.path(entry['path'])
        if not self.valid_hash(entry.get('sha256')) or not path.is_file():
            raise ValueError('Missing input identity: ' + str(path))
        raw = path.read_bytes()
        if sha(raw) != entry['sha256']:
            raise ValueError('Input checksum mismatch: ' + str(path.relative_to(self.root)))
        relative = str(path.relative_to(self.root))
        if relative in self.inputs and self.inputs[relative] != entry['sha256']:
            raise ValueError('Conflicting input pins')
        self.inputs[relative] = entry['sha256']
        return path, raw

    def _schemas(self):
        from jsonschema import Draft202012Validator
        _, raw = self.pinned({'path': self.base['schema_path'], 'sha256': self.base['schema_sha256']})
        schema = parse(raw)
        Draft202012Validator.check_schema(schema)
        return {kind: Draft202012Validator({'$schema': schema.get('$schema', 'https://json-schema.org/draft/2020-12/schema'),
                                          '$ref': '#/$defs/' + kind, '$defs': schema['$defs']})
                for kind in ('Source', 'Learning', 'Relation')}

    @staticmethod
    def unique(records, label):
        out = {}
        if not isinstance(records, list):
            raise ValueError(label + ' collection must be an array')
        for record in records:
            ident = record.get('id') if isinstance(record, dict) else None
            if not isinstance(ident, str) or not ident or ident in out:
                raise ValueError('Missing/duplicate ' + label + ' ID')
            out[ident] = record
        return out

    def records(self, entry):
        _, raw = self.pinned(entry)
        fmt = entry.get('format', 'jsonl')
        if fmt == 'json':
            records = parse(raw)
            if not isinstance(records, list):
                raise ValueError('JSON replacement must be an array')
            lines = [canonical(r) + b'\n' for r in records]
        elif fmt == 'jsonl':
            lines = raw.splitlines(keepends=True)
            if any(not line.endswith(b'\n') or line == b'\n' for line in lines):
                raise ValueError('JSONL requires one record per LF-terminated line')
            records = [parse(line) for line in lines]
        else:
            raise ValueError('Unsupported replacement format')
        if any(len(line) > MAX_RECORD for line in lines):
            raise ValueError('Replacement record exceeds 8 MiB')
        return records, lines

    def scope(self, entry):
        scope = entry.get('source_ids')
        if not isinstance(scope, list) or not scope or any(s not in self.sources for s in scope) or len(set(scope)) != len(scope):
            raise ValueError('Explicit unique source scope required')
        return set(scope)

    def prepare_metadata(self):
        metadata = {k: copy.deepcopy(v) for k, v in self.base.items() if k not in DERIVED}
        metadata['sources'] = [self.sources[s['id']] for s in self.base['sources']]
        self.coverage_changed = []
        coverage = copy.deepcopy(self.base.get('coverage', []))
        used = set()
        for entry in self.plan.get('coverage_replacements', []):
            scope = self.scope(entry)
            if used & scope:
                raise ValueError('Overlapping coverage replacement scopes')
            used |= scope
            selected = [r for r in coverage if set(r.get('source_ids', [])) & scope]
            if any(set(r.get('source_ids', [])) - scope for r in selected):
                raise ValueError('Coverage scope omits a co-owning source')
            if sha(canonical(selected)) != entry['preimage_sha256']:
                raise ValueError('Coverage preimage mismatch')
            _, raw = self.pinned(entry)
            replacement = parse(raw)
            if not isinstance(replacement, list) or any(not isinstance(r, dict) or not r.get('source_ids') or set(r['source_ids']) - scope for r in replacement):
                raise ValueError('Coverage replacement escapes source scope')
            first = next((i for i, r in enumerate(coverage) if set(r.get('source_ids', [])) & scope), len(coverage))
            coverage = [r for i, r in enumerate(coverage) if i < first] + replacement + [r for i, r in enumerate(coverage) if i >= first and not set(r.get('source_ids', [])) & scope]
            self.coverage_changed.append(sorted(scope))
        metadata['coverage'] = coverage
        verification = copy.deepcopy(self.base.get('verification', {}))
        if not isinstance(verification, dict):
            raise ValueError('Verification must be an object')
        samples = verification.get('samples', [])
        if not isinstance(samples, list):
            raise ValueError('Samples must be an array')
        used = set()
        for entry in self.plan.get('sample_replacements', []):
            sid = entry['source_id']
            if sid not in self.sources or sid in used:
                raise ValueError('Unknown/duplicate sample scope')
            used.add(sid)
            selected = [s for s in samples if s.get('source_id') == sid]
            if sha(canonical(selected)) != entry['preimage_sha256']:
                raise ValueError('Samples preimage mismatch')
            _, raw = self.pinned(entry)
            replacement = parse(raw)
            if not isinstance(replacement, list) or any(not isinstance(s, dict) or s.get('source_id') != sid for s in replacement):
                raise ValueError('Samples replacement escapes source scope')
            # The source-level preimage authenticates what is being replaced;
            # it does not justify silently discarding individual observations.
            # Match identical samples with multiplicity and require an explicit
            # decision, bound to each old sample's full payload, for the rest.
            remaining = list(replacement)
            removed = []
            for old in selected:
                match = next((i for i, candidate in enumerate(remaining) if same(old, candidate)), None)
                if match is None:
                    removed.append(sha(canonical(old)))
                else:
                    remaining.pop(match)
            decisions = entry.get('invalidations', [])
            if not isinstance(decisions, list) or any(not isinstance(d, dict) or set(d) != {'preimage_sha256', 'reason'}
                    or not isinstance(d['preimage_sha256'], str) or not isinstance(d['reason'], str)
                    or not d['reason'].strip() for d in decisions):
                raise ValueError('Invalid sample invalidation decision')
            if sorted(removed) != sorted(d['preimage_sha256'] for d in decisions):
                raise ValueError('Sample removal requires exact preimage and reason')
            first = next((i for i, s in enumerate(samples) if s.get('source_id') == sid), len(samples))
            samples = samples[:first] + replacement + [s for s in samples[first:] if s.get('source_id') != sid]
        verification['samples'] = samples
        metadata['verification'] = verification
        reconciliations = copy.deepcopy(self.base.get('source_reconciliation', []))
        used = set()
        for entry in self.plan.get('reconciliation_replacements', []):
            sid = entry['source_id']
            if sid not in self.sources or sid in used:
                raise ValueError('Unknown/duplicate reconciliation scope')
            used.add(sid)
            selected = [r for r in reconciliations if r.get('source_id') == sid]
            if sha(canonical(selected)) != entry['preimage_sha256']:
                raise ValueError('Reconciliation preimage mismatch')
            _, raw = self.pinned(entry)
            replacement = parse(raw)
            if not isinstance(replacement, list) or any(not isinstance(r, dict) or r.get('source_id') != sid for r in replacement):
                raise ValueError('Reconciliation replacement escapes source scope')
            first = next((i for i, r in enumerate(reconciliations) if r.get('source_id') == sid), len(reconciliations))
            reconciliations = reconciliations[:first] + replacement + [r for r in reconciliations[first:] if r.get('source_id') != sid]
        metadata['source_reconciliation'] = reconciliations
        metadata['parent_publication'] = self.base['id']
        metadata['parent_content_identity'] = copy.deepcopy(self.base.get('content_identity'))
        metadata['created_at'] = self.plan.get('created_at') or dt.datetime.now(dt.timezone.utc).isoformat()
        metadata['national_release_ready'] = False
        metadata['publication_kind'] = 'global_source_update_candidate'
        metadata['update_scope'] = {'version': 'common-base-composition/1', 'mode': 'reviewed-source-delta-union',
                                    'base_publication': self.base['id'], 'base_artifact_sha256': self.base_sha,
                                    'target_source_ids': sorted(self.target_sources),
                                    'source_metadata_target_ids': sorted(c['source_id'] for c in self.metadata_changes),
                                    'actor_id': self.plan.get('actor_id', 'curriculos-abertos:common-base-composer'),
                                    'actor_type': 'automated', 'plan_sha256': self.plan_sha}
        # Old provenance remains historical and must not masquerade as the new
        # compositor's receipts or technical identity.
        old_provenance = {k: metadata.pop(k) for k in ('orchestration_provenance', 'orchestration_sha256', 'technical_identity_payload', 'technical_events_sha256') if k in metadata}
        inherited_build = {k: metadata.pop(k) for k in ('producer_fingerprint', 'build_context', 'changelog', 'coverage_statement') if k in metadata}
        metadata['producer_fingerprint'] = {'algorithm': 'sha256-of-composer-file-bytes',
                                            'path': 'scripts/compose-common-base.py', 'sha256': self.composer_sha,
                                            'scope': 'Artifact composition only; not the current extraction parser or a new extraction.'}
        metadata['build_context'] = {'operation': 'common-base-composition/1', 'plan_sha256': self.plan_sha,
                                     'actor_id': metadata['update_scope']['actor_id'], 'actor_type': 'automated',
                                     'base_manifest_sha256': self.base_sha,
                                     'staging': 'private filesystem candidate; no database import or default promotion',
                                     'new_extraction_performed': False,
                                     'runtime': {'implementation': sys.implementation.name, 'python': sys.version.split()[0]},
                                     'historical_input_build_context': 'common_base_consolidation.inherited_build_metadata'}
        metadata['changelog'] = [{'type': 'common_base_composition', 'base_publication': self.base['id'],
                                  'plan_sha256': self.plan_sha, 'source_replacement_ids': sorted(self.target_sources),
                                  'source_metadata_target_ids': sorted(c['source_id'] for c in self.metadata_changes),
                                  'description': 'Private union of explicitly pinned reviewed source deltas; historical changelog is retained separately.'}]
        sp_items_changed = any(self.old_sources[sid].get('uf') == 'SP' for sid in self.target_sources)
        sp_statement = ('SP has explicit source replacements requiring separate revalidation.' if sp_items_changed
                        else 'SP curriculum records are inherited unchanged from the pinned base; historical SP acceptance remains tied to its original evidence.')
        metadata['coverage_statement'] = ('Private common continuation base with explicitly scoped deltas. ' + sp_statement
                                           + ' Composition does not establish new documentary or pedagogical acceptance, progressive readiness or national release.')
        metadata['common_base_consolidation'] = {'version': 'common-base-composition/1', 'plan_path': str(self.plan_path.relative_to(self.root)),
                                               'plan_sha256': self.plan_sha, 'composer_sha256': self.composer_sha, 'base_manifest_sha256': self.base_sha,
                                               'ancestors': self.ancestors, 'inherited_historical_provenance': old_provenance,
                                               'inherited_build_metadata': inherited_build,
                                               'provenance': self.plan.get('provenance', {}),
                                               'acceptance': 'No new documentary, pedagogical, runtime or national acceptance is asserted by composition.'}
        return metadata

    def read_part(self, part):
        path = self.path(part['path'])
        if not path.is_relative_to((self.root / 'data/bundles').resolve()):
            raise ValueError('Base shard outside data/bundles')
        if part.get('kind') not in ('items', 'relations') or not 0 < part.get('decoded_bytes', 0) <= MAX_PART or not 0 < part.get('records', 0) <= MAX_RECORDS:
            raise ValueError('Invalid base shard bounds')
        if path.stat().st_size != part['bytes'] or _hash_file(path) != part['sha256']:
            raise ValueError('Base shard checksum/size mismatch: ' + part['path'])
        with gzip.open(path, 'rb') as stream:
            decoded = stream.read(MAX_PART + 1)
        if len(decoded) != part['decoded_bytes'] or sha(decoded) != part['decoded_sha256']:
            raise ValueError('Base shard decoded mismatch')
        lines = decoded.splitlines(keepends=True)
        if len(lines) != part['records'] or any(not line.endswith(b'\n') or line == b'\n' or len(line) > MAX_RECORD for line in lines):
            raise ValueError('Base shard record bounds/count mismatch')
        return decoded, lines

    def validate_item(self, item):
        if has_nul(item):
            raise ValueError('NUL in item')
        source = self.sources.get(item.get('source_id'))
        if source is None or source.get('uf') != item.get('uf'):
            raise ValueError('Item source/UF mismatch')
        if any(p.get('stage') not in source.get('stages', []) for p in item.get('positions', [])):
            raise ValueError('Item position stage not in source')
        if any(e.get('source_id') not in self.sources for e in item.get('evidence', [])):
            raise ValueError('Unknown item evidence source')

    def relation_scope(self, record, sources):
        member_sources = {sources.get(m.get('item_id')) for m in record.get('members', [])}
        evidence_sources = {e.get('source_id') for e in record.get('evidence', [])}
        matches = [e['index'] for e in self.relation_entries if (member_sources | evidence_sources) & e['scope']]
        if len(matches) > 1:
            raise ValueError('A relation touches multiple replacement scopes; combine them explicitly')
        return matches[0] if matches else None

    def scan_base(self):
        self.source_counts = {sid: 0 for sid in self.replacements}
        self.source_hashes = {sid: hashlib.sha256() for sid in self.replacements}
        self.source_last = {}
        self.item_sources = {}
        sample_scopes = {e['source_id'] for e in self.plan.get('sample_replacements', [])}
        sample_ids = {s.get('item_id') for s in self.base.get('verification', {}).get('samples', []) if s.get('source_id') in self.replacements}
        # A sample-only update does not replace item shards. Load its proposed
        # anchors from the immutable base so it receives the same binding checks.
        sample_ids.update(s.get('item_id') for s in self.metadata['verification']['samples']
                          if s.get('source_id') in sample_scopes and s.get('source_id') not in self.replacements)
        self.old_sample_items = {}
        self.old_relation_records = {}
        self.relation_counts = {e['index']: 0 for e in self.relation_entries}
        self.relation_hashes = {e['index']: hashlib.sha256() for e in self.relation_entries}
        self.relation_last = {}
        hashes = {k: hashlib.sha256() for k in ('items', 'relations')}
        self.outside_before = {k: hashlib.sha256() for k in ('items', 'relations')}
        self.outside_before_counts = {'items': 0, 'relations': 0}
        counts = {'items': 0, 'relations': 0}
        seen_relations = set()
        started_relations = False
        part_paths = set()
        for pi, part in enumerate(self.base['parts']):
            if part['path'] in part_paths:
                raise ValueError('Duplicate base shard path')
            part_paths.add(part['path'])
            if part['kind'] == 'relations':
                started_relations = True
            elif started_relations:
                raise ValueError('Base items must precede relations')
            decoded, lines = self.read_part(part)
            hashes[part['kind']].update(decoded)
            counts[part['kind']] += len(lines)
            for ri, line in enumerate(lines):
                record = parse(line)
                if part['kind'] == 'items':
                    ident = record.get('id')
                    if not isinstance(ident, str) or not ident or ident in self.item_sources:
                        raise ValueError('Duplicate/missing base item ID')
                    self.item_sources[ident] = record.get('source_id')
                    if ident in sample_ids:
                        self.old_sample_items[ident] = record
                    self.schema['Learning'].validate(record)
                    # Validate against original metadata: the proposed source
                    # may deliberately change stages and is checked below.
                    if record.get('source_id') not in self.old_sources:
                        raise ValueError('Unknown base item source')
                    sid = record.get('source_id')
                    if sid in self.replacements:
                        self.source_counts[sid] += 1
                        self.source_hashes[sid].update(line)
                        self.source_last[sid] = (pi, ri)
                    else:
                        self.outside_before['items'].update(line)
                        self.outside_before_counts['items'] += 1
                else:
                    ident = record.get('id')
                    if not isinstance(ident, str) or not ident or ident in seen_relations:
                        raise ValueError('Duplicate/missing base relation ID')
                    seen_relations.add(ident)
                    self.schema['Relation'].validate(record)
                    index = self.relation_scope(record, self.item_sources)
                    if index is not None:
                        self.relation_counts[index] += 1
                        self.relation_hashes[index].update(line)
                        self.relation_last[index] = (pi, ri)
                        self.old_relation_records[ident] = (index, record)
                    else:
                        self.outside_before['relations'].update(line)
                        self.outside_before_counts['relations'] += 1
        if counts['items'] != self.base['item_count'] or counts['relations'] != self.base['relation_count'] or len(self.old_sources) != self.base['source_count']:
            raise ValueError('Base collection counts mismatch')
        for kind in hashes:
            if self.base.get('content_identity', {}).get(kind + '_jsonl_sha256') != hashes[kind].hexdigest():
                raise ValueError('Base collection identity mismatch: ' + kind)
        for sid, entry in self.source_entries.items():
            if self.source_counts[sid] != entry['expected_before_count'] or self.source_hashes[sid].hexdigest() != entry['expected_before_jsonl_sha256']:
                raise ValueError('Complete source preimage mismatch: ' + sid)
        for entry in self.relation_entries:
            index, pin = entry['index'], entry['entry']
            if self.relation_counts[index] != pin['expected_before_count'] or self.relation_hashes[index].hexdigest() != pin['expected_before_jsonl_sha256']:
                raise ValueError('Complete relation preimage mismatch')
        self.new_item_sources = {ident: sid for ident, sid in self.item_sources.items() if sid not in self.replacements}
        for sid, records in self.replacements.items():
            for record in records:
                if record['id'] in self.new_item_sources:
                    raise ValueError('Replacement item ID collides outside target')
                self.new_item_sources[record['id']] = sid
        sample_scopes = {e['source_id'] for e in self.plan.get('sample_replacements', [])}
        proposed_targets = {r['id']: r for rows in self.replacements.values() for r in rows}
        for sample in self.base.get('verification', {}).get('samples', []):
            sid, ident = sample.get('source_id'), sample.get('item_id')
            if sid not in self.replacements or sid in sample_scopes:
                continue
            old, new = self.old_sample_items.get(ident), proposed_targets.get(ident)
            if old is None or new is None or any(not same(old.get(k), new.get(k)) for k in ('text', 'code', 'positions', 'evidence')):
                raise ValueError('Changed sampled item requires explicit sample replacement: ' + str(ident))
        for sample in self.metadata['verification']['samples']:
            sid, ident = sample.get('source_id'), sample.get('item_id')
            if sid not in self.replacements and sid not in sample_scopes:
                continue
            item = proposed_targets.get(ident) if sid in self.replacements else self.old_sample_items.get(ident)
            if item is None or item.get('source_id') != sid:
                raise ValueError('Proposed sample has missing/foreign item')
            self.validate_sample_anchor(sample, item, self.sources[sid])
        for entry in self.relation_entries:
            new = self.unique(entry['records'], 'replacement relation')
            for record in entry['records']:
                if self.relation_scope(record, self.new_item_sources) != entry['index']:
                    raise ValueError('Replacement relation escapes source scope')
            # A scoped replacement cannot drop another UF/source's member.
            for ident, (index, old) in self.old_relation_records.items():
                if index != entry['index']:
                    continue
                protected = [m for m in old.get('members', []) if self.item_sources.get(m.get('item_id')) not in entry['scope'] and self.old_sources.get(self.item_sources.get(m.get('item_id')), {}).get('uf') != 'BR']
                if protected and (ident not in new or any(not any(same(m, candidate) for candidate in new[ident].get('members', [])) for m in protected)):
                    raise ValueError('Cross-source relation member would be lost')

    @staticmethod
    def validate_sample_anchor(sample, item, source):
        if (sample.get('source_id') != source.get('id') or item.get('source_id') != source.get('id')
                or sample.get('uf') != item.get('uf') or item.get('uf') != source.get('uf')
                or sample.get('artifact_sha256') != source.get('sha256')
                or type(sample.get('page')) is not int or sample['page'] < 1
                or type(sample.get('literal_text_in_page')) is not bool
                or 'code' not in sample or 'code' not in item or sample['code'] != item['code']):
            raise ValueError('Proposed sample source/page/code binding mismatch')
        if not any(e.get('source_id') == sample['source_id'] and e.get('page') == sample['page'] for e in item.get('evidence', [])):
            raise ValueError('Proposed sample page evidence binding mismatch')
        if ('text' in sample and sample['text'] != item.get('text')) or ('text_sha256' in sample and sample['text_sha256'] != sha(item.get('text', '').encode())):
            raise ValueError('Proposed sample text binding mismatch')
        if 'evidence' in sample and not same(sample['evidence'], item.get('evidence')):
            raise ValueError('Proposed sample evidence binding mismatch')
        positions = [p for p in item.get('positions', []) if p.get('stage') == sample.get('stage')
                     and (p.get('component') or p.get('area') or None) == sample.get('component')]
        if not positions:
            raise ValueError('Proposed sample stage/component binding mismatch')
        if 'positions' in sample and not same(sample['positions'], item.get('positions')):
            raise ValueError('Proposed sample full positions binding mismatch')
        if 'position' in sample and (not isinstance(sample['position'], list) or not sample['position']
                or not all(any(same(p, current) for current in positions) for p in sample['position'])):
            raise ValueError('Proposed sample stratum position binding mismatch')
        year = sample.get('year_stratum')
        if year is not None:
            if type(year) is int:
                if (not 1 <= year <= 12
                        or not any(any(same(year, y) for y in p.get('years', [])) for p in positions)
                        or ('position' in sample and not any(any(same(year, y) for y in p.get('years', [])) for p in sample['position']))):
                    raise ValueError('Proposed sample year binding mismatch')
            elif isinstance(year, str) and year.strip():
                # Some curricula are organized by printed column or competency
                # strata rather than numeric years. Accept those labels only
                # when the exact sample item and label share a source census unit.
                matches = []
                for census in source.get('progressive_census', []):
                    if (census.get('stage') != sample.get('stage')
                            or census.get('component') != sample.get('component')):
                        continue
                    for unit in census.get('units', []):
                        anchor = unit.get('primary_position_anchor', {})
                        anchored_column = None
                        if (isinstance(anchor, dict) and isinstance(anchor.get('section'), str)
                                and type(anchor.get('column')) is int and isinstance(census.get('component'), str)):
                            anchored_column = f"{anchor['section']} / column {anchor['column']} / {census['component']}"
                        if ((unit.get('stratum') == year or unit.get('label') == year or anchored_column == year)
                                and item.get('id') in unit.get('item_ids', [])):
                            matches.append(unit)
                if len(matches) != 1:
                    raise ValueError('Proposed sample census-stratum binding mismatch')
            else:
                raise ValueError('Proposed sample year binding mismatch')

    @staticmethod
    def chunks(lines):
        chunk, length = [], 0
        for line in lines:
            if len(line) > MAX_RECORD:
                raise ValueError('Output record exceeds bound')
            if chunk and (len(chunk) >= MAX_RECORDS or length + len(line) > MAX_PART):
                yield b''.join(chunk), len(chunk)
                chunk, length = [], 0
            chunk.append(line)
            length += len(line)
        if chunk:
            yield b''.join(chunk), len(chunk)

    def outputs(self):
        cursors = {sid: 0 for sid in self.replacements}
        rel_cursors = {e['index']: 0 for e in self.relation_entries}
        pending_sources = sorted(set(self.replacements) - set(self.source_last))
        pending_relations = sorted(set(rel_cursors) - set(self.relation_last))
        last_items = max((i for i, p in enumerate(self.base['parts']) if p['kind'] == 'items'), default=-1)

        def extra(kind):
            values = pending_sources if kind == 'items' else pending_relations
            for key in values:
                rows = self.replacement_lines[key] if kind == 'items' else self.relation_entries[key]['lines']
                for raw, count in self.chunks(rows):
                    yield self.new_output(kind, 'append-' + str(key), raw, count)

        for pi, part in enumerate(self.base['parts']):
            decoded, lines = self.read_part(part)
            changed, out = False, []
            for ri, line in enumerate(lines):
                record = parse(line)
                if part['kind'] == 'items':
                    sid = record.get('source_id')
                    if sid not in self.replacements:
                        out.append(line)
                        continue
                    rows = self.replacement_lines[sid]
                    cursor = cursors[sid]
                    if cursor < len(rows):
                        out.append(rows[cursor])
                        cursor += 1
                    if self.source_last[sid] == (pi, ri):
                        out.extend(rows[cursor:])
                        cursor = len(rows)
                    cursors[sid] = cursor
                    changed = True
                else:
                    index = self.relation_scope(record, self.item_sources)
                    if index is None:
                        out.append(line)
                        continue
                    rows = self.relation_entries[index]['lines']
                    cursor = rel_cursors[index]
                    if cursor < len(rows):
                        out.append(rows[cursor])
                        cursor += 1
                    if self.relation_last[index] == (pi, ri):
                        out.extend(rows[cursor:])
                        cursor = len(rows)
                    rel_cursors[index] = cursor
                    changed = True
            if not changed:
                yield {'part': copy.deepcopy(part), 'decoded': decoded, 'compressed': None, 'shared': True}
            else:
                for ci, (raw, count) in enumerate(self.chunks(out)):
                    yield self.new_output(part['kind'], f'{pi:05d}-{ci:05d}', raw, count)
            if pi == last_items:
                yield from extra('items')
        if last_items == -1:
            raise ValueError('Empty item base unsupported')
        yield from extra('relations')

    def new_output(self, kind, suffix, raw, count):
        # Slugs for append sources are source IDs already constrained by schema;
        # still use a hash so filenames never depend on untrusted separators.
        suffix = sha(suffix.encode())[:16]
        name = kind + '-rewrite-' + suffix + '.jsonl.gz'
        zipped = gzip.compress(raw, compresslevel=6, mtime=0)
        part = {'kind': kind, 'path': str((self.output_dir / name).relative_to(self.root)),
                'sha256': sha(zipped), 'bytes': len(zipped), 'decoded_sha256': sha(raw),
                'decoded_bytes': len(raw), 'records': count}
        return {'part': part, 'decoded': raw, 'compressed': zipped, 'shared': False}

    def preflight(self):
        self.scan_base()
        ids, parents, relation_ids = set(), {}, set()
        parts, hashes = [], {k: hashlib.sha256() for k in ('items', 'relations')}
        counts = {'items': 0, 'relations': 0}
        outside = {k: hashlib.sha256() for k in ('items', 'relations')}
        changed_bytes, shared, new = 0, 0, 0
        outside_counts = {'items': 0, 'relations': 0}
        for output in self.outputs():
            part = output['part']
            parts.append(part)
            hashes[part['kind']].update(output['decoded'])
            if output['shared']:
                shared += 1
            else:
                changed_bytes += part['bytes'] + 2 * 512
                new += 1
            for line in output['decoded'].splitlines(keepends=True):
                record = parse(line)
                counts[part['kind']] += 1
                if part['kind'] == 'items':
                    ident = record['id']
                    if ident in ids:
                        raise ValueError('Duplicate proposed item ID')
                    ids.add(ident)
                    self.validate_item(record)
                    if record.get('parent_id'):
                        parents[ident] = record['parent_id']
                    if record['source_id'] not in self.target_sources:
                        outside['items'].update(line)
                        outside_counts['items'] += 1
                else:
                    ident = record['id']
                    if has_nul(record):
                        raise ValueError('NUL in relation')
                    if ident in relation_ids:
                        raise ValueError('Duplicate proposed relation ID')
                    relation_ids.add(ident)
                    members = record.get('members', [])
                    pairs = {(m.get('item_id'), m.get('role')) for m in members}
                    if len(pairs) != len(members) or not {'source', 'target'} <= {r for _, r in pairs} or any(i not in ids for i, _ in pairs):
                        raise ValueError('Dangling/invalid proposed relation member')
                    if any(e.get('source_id') not in self.sources for e in record.get('evidence', [])):
                        raise ValueError('Unknown relation evidence source')
                    if self.relation_scope(record, self.new_item_sources) is None:
                        outside['relations'].update(line)
                        outside_counts['relations'] += 1
        for kind in outside:
            if outside[kind].hexdigest() != self.outside_before[kind].hexdigest() or outside_counts[kind] != self.outside_before_counts[kind]:
                raise ValueError('Outside-target bytes/counts changed: ' + kind)
        if any(parent not in ids for parent in parents.values()):
            raise ValueError('Dangling proposed structural parent')
        resolved = set()
        for child in parents:
            cursor, visited = child, set()
            while cursor in parents and cursor not in resolved:
                if cursor in visited:
                    raise ValueError('Proposed structural cycle')
                visited.add(cursor)
                cursor = parents[cursor]
            resolved.update(visited)
        identity = {k + '_jsonl_sha256': v.hexdigest() for k, v in hashes.items()}
        identity_payload = {k: v for k, v in self.metadata.items() if k != 'created_at'}
        identity_payload.update(identity, item_count=counts['items'], relation_count=counts['relations'])
        full_identity = sha(canonical(identity_payload))
        manifest = {**self.metadata, 'format': 'curriculos-abertos/sharded-v1', 'id': 'ca-' + full_identity[:20],
                    'item_count': counts['items'], 'relation_count': counts['relations'], 'source_count': len(self.sources),
                    'parts': parts, 'content_identity': {'algorithm': 'common-base-exact-jsonl-sha256/1', 'sha256': full_identity, **identity}}
        manifest_bytes = canonical(manifest) + b'\n'
        changed_bytes += len(manifest_bytes) + 1024 * 1024
        self.preflight_result = {'manifest': manifest, 'manifest_bytes': manifest_bytes, 'manifest_sha256': sha(manifest_bytes),
                                 'expected_output_bytes': changed_bytes, 'parts': parts,
                                 'report': {'version': 'common-base-preservation/1', 'plan_sha256': self.plan_sha,
                                            'base_publication': self.base['id'], 'base_manifest_sha256': self.base_sha,
                                            'candidate_publication': manifest['id'], 'candidate_manifest_sha256': sha(manifest_bytes),
                                            'item_count': counts['items'], 'relation_count': counts['relations'], 'source_count': len(self.sources),
                                            'shared_shards': shared, 'new_shards': new,
                                            'source_replacements': [{'source_id': sid, 'before_count': self.source_counts[sid], 'after_count': len(self.replacements[sid]), 'before_jsonl_sha256': self.source_hashes[sid].hexdigest()} for sid in sorted(self.replacements)],
                                            'metadata_changes': self.metadata_changes,
                                            'untouched_source_metadata_sha256': sha(canonical([self.old_sources[s['id']] for s in self.base['sources'] if s['id'] not in {c['source_id'] for c in self.metadata_changes}])),
                                            'reconciliation_replacement_sources': sorted(e['source_id'] for e in self.plan.get('reconciliation_replacements', [])),
                                            'coverage_replacement_scopes': self.coverage_changed,
                                            'sample_replacement_sources': sorted(e['source_id'] for e in self.plan.get('sample_replacements', [])),
                                            'outside_target_jsonl_sha256': {k: h.hexdigest() for k, h in outside.items()},
                                            'outside_target_before_jsonl_sha256': {k: h.hexdigest() for k, h in self.outside_before.items()},
                                            'outside_target_record_counts': outside_counts,
                                            'outside_target_bytes_equal': True,
                                            'outside_target_preservation': 'Original non-target JSONL bytes are emitted unchanged; untouched shards are referenced by immutable checksum.',
                                            'inputs': dict(sorted(self.inputs.items())), 'ancestors': self.ancestors,
                                            'validated': ['input and shard hashes/counts', 'schema', 'source/UF/stage', 'unique IDs', 'parent existence/cycles', 'relation members/evidence', 'exact source preimages'],
                                            'limitations': ['No database import or JSONB equality', 'No runtime/journey or documentary revalidation', 'Shared ancestor shards must remain retained and included in exports/backups', 'Exclusivity and semantic review are caller responsibilities'],
                                            'advertised': False, 'national_release_ready': False}}
        return self.preflight_result

    def execute(self, operation_entry_ref=None):
        if self.operation_kind in ('unknown', 'mixed'):
            raise ValueError('Unsupported or mixed progressive-em canonical operation scope')
        if self.operation_kind == 'go_combined_v3' and operation_entry_ref is None:
            raise ValueError('Combined GO /3 operation requires an external pinned operation entry')
        if self.operation_kind == 'none' and operation_entry_ref is not None:
            raise ValueError('Operation entry cannot be applied to an unrelated plan')
        if self.requires_se_cn_operation_entry and operation_entry_ref is None:
            raise ValueError('This progressive-em SE CN metadata operation requires an external pinned operation entry')
        if self.requires_se_cn_operation_entry and operation_entry_ref is not None:
            module_path = self.root / 'pipeline/progressive_em_operation_admission.py'
            spec = importlib.util.spec_from_file_location('progressive_em_operation_admission', module_path)
            if spec is None or spec.loader is None:
                raise ValueError('Progressive-em operation admission validator is unavailable')
            admission_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(admission_module)
            admission_module.validate_operation_entry_header(
                self.root, self.plan_path, self.plan, self.plan_sha,
                operation_entry_ref, canonical)
        elif self.operation_kind == 'go_combined_v3':
            module_path = self.root / 'pipeline/progressive_em_operation_admission.py'
            spec = importlib.util.spec_from_file_location('progressive_em_operation_admission', module_path)
            if spec is None or spec.loader is None:
                raise ValueError('Progressive-em operation admission validator is unavailable')
            admission_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(admission_module)
            admission_module.validate_go_combined_operation_entry_header(
                self.root, self.plan_path, self.plan, self.plan_sha,
                operation_entry_ref, canonical, self.composer_sha)
        elif not self.requires_se_cn_operation_entry and operation_entry_ref is not None:
            raise ValueError('An SE CN operation entry cannot be applied to an unrelated plan')
        if self.preflight_result is None:
            self.preflight()
        execution = self.plan.get('execution', {})
        self.pinned({'path': execution['retention_path'], 'sha256': execution['retention_sha256']})
        reserve = execution.get('minimum_free_gib', 20)
        budget = execution.get('max_output_bytes')
        if not isinstance(reserve, (int, Decimal)) or reserve < 15:
            raise ValueError('Disk reserve must be at least 15 GiB')
        if type(budget) is not int or budget < self.preflight_result['expected_output_bytes']:
            raise ValueError('Registered output budget is insufficient')
        if shutil.disk_usage(self.root).free < int(reserve * 1024 ** 3) + self.preflight_result['expected_output_bytes']:
            raise ValueError('Insufficient disk reserve for composition')
        if _hash_file(Path(__file__)) != self.composer_sha:
            raise ValueError('Composer code changed after preflight')
        for path, expected in self.inputs.items():
            if _hash_file(self.path(path)) != expected:
                raise ValueError('Input changed after preflight: ' + path)
        operation_entry_result = None
        if self.requires_se_cn_operation_entry:
            module_path = self.root / 'pipeline/progressive_em_operation_admission.py'
            spec = importlib.util.spec_from_file_location('progressive_em_operation_admission', module_path)
            if spec is None or spec.loader is None:
                raise ValueError('Progressive-em operation admission validator is unavailable')
            admission_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(admission_module)
            operation_entry_result = admission_module.validate_operation_entry(
                self.root, self.plan_path, self.plan, self.plan_sha, self.preflight_result,
                self.old_sample_items, operation_entry_ref, canonical)
        elif self.operation_kind == 'go_combined_v3':
            operation_entry_result = admission_module.validate_go_combined_operation_entry(
                self.root, self, self.preflight_result, operation_entry_ref)
        # All semantic/input preconditions have been checked before first write.
        self.output_dir.mkdir(mode=0o700)
        written = 0
        for index, output in enumerate(self.outputs()):
            if output['part'] != self.preflight_result['parts'][index]:
                raise ValueError('Output changed after preflight; retain partial output for diagnosis')
            if output['shared']:
                continue
            if shutil.disk_usage(self.root).free < int(reserve * 1024 ** 3) + len(output['compressed']):
                raise ValueError('Disk reserve reached; retain partial output')
            destination = self.path(output['part']['path'], exists=False)
            with destination.open('xb') as stream:
                stream.write(output['compressed'])
            with Path(str(destination) + '.sha256').open('xb') as stream:
                stream.write((output['part']['sha256'] + '  ' + destination.name + '\n').encode())
            written += destination.stat().st_size
            if written > budget:
                raise ValueError('Output budget reached; retain partial output')
        if index + 1 != len(self.preflight_result['parts']):
            raise ValueError('Output part count changed after preflight')
        manifest_path = self.output_dir / 'snapshot.manifest.json'
        with manifest_path.open('xb') as stream:
            stream.write(self.preflight_result['manifest_bytes'])
        with Path(str(manifest_path) + '.sha256').open('xb') as stream:
            stream.write((self.preflight_result['manifest_sha256'] + '  ' + manifest_path.name + '\n').encode())
        report = {**self.preflight_result['report'], 'status': 'composed_private',
                  'manifest_path': str(manifest_path.relative_to(self.root)),
                  'written_shard_bytes': written, 'retention_path': execution['retention_path'],
                  'retention_sha256': execution['retention_sha256'], 'inputs': dict(sorted(self.inputs.items()))}
        if operation_entry_result is not None:
            if self.operation_kind != 'go_combined_v3':
                report['operation_entry_validation'] = operation_entry_result
        with (self.output_dir / 'preservation-report.json').open('xb') as stream:
            stream.write(canonical(report) + b'\n')
        if operation_entry_result is not None:
            manifest_readback = manifest_path.read_bytes()
            if sha(manifest_readback) != self.preflight_result['manifest_sha256'] or manifest_readback != self.preflight_result['manifest_bytes']:
                raise ValueError('CN operation manifest readback differs from the pinned Composer preflight')
            report_readback = parse((self.output_dir / 'preservation-report.json').read_bytes())
            if not same(report_readback, report):
                raise ValueError('CN operation preservation report readback differs from the written result')
        if self.operation_kind == 'go_combined_v3':
            admission_module.validate_go_combined_readback(
                self.root, self, self.preflight_result, report, operation_entry_ref)
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--root', default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument('--execute', action='store_true', help='Write only after complete preflight and pinned retention admission')
    parser.add_argument('--operation-entry', help='External pinned progressive-em SE/CN /1 or GO combined canonical /3 operation-entry JSON')
    parser.add_argument('--operation-entry-sha256', help='Exact SHA-256 pin for --operation-entry')
    args = parser.parse_args()
    if bool(args.operation_entry) != bool(args.operation_entry_sha256):
        parser.error('--operation-entry and --operation-entry-sha256 must be provided together')
    if (args.operation_entry or args.operation_entry_sha256) and not args.execute:
        parser.error('Operation-entry pins are accepted only with --execute')
    composer = Composer(args.root, args.plan)
    operation_ref = ({'path': args.operation_entry, 'sha256': args.operation_entry_sha256}
                     if args.operation_entry else None)
    if args.execute:
        report = composer.execute(operation_ref)
    else:
        result = composer.preflight()
        report = {**result['report'], 'status': 'preflight_only', 'expected_output_bytes': result['expected_output_bytes']}
    print(canonical(report).decode())


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        print('Composition refused: ' + str(error), file=sys.stderr)
        raise SystemExit(1)
