"""A functional beta gate, separate from whole-document reconciliation.

The denominator is the current declared curricular scope inventory. Documentary
context may be retained in located blocks; logos and repeated ornaments do not
create learning obligations. Nothing in this module changes records or receipts.
"""
from __future__ import annotations

import collections
import gzip
import hashlib
import json
import os
import re
import unicodedata
from contextlib import ExitStack
from pathlib import Path
from stat import S_ISREG
from urllib.parse import urlparse

from validate_artifact import contains_nul, validate_artifact, validators
from documentary_roles import documentary_role
from progressive_census import (census_attests_sample_position, validate_scope_census,
                                verified_deferred_census_ids)
from progressive_literal_text import exact_sample_fragments, exact_source_excerpt, exact_excerpt_on_page


def _literal_evidence_decision(profile, item, source_id, pages, *,
                               legacy_evidence_check_passed=None,
                               legacy_body_excerpt_results=None):
    """Decide literal evidence from already-read pages and check results.

    PDF access, extraction, and legacy ingestion checks stay in the caller. This
    helper contains only the profile-specific decision over explicit inputs.
    """
    if profile == 'progressive-em':
        evidence = item.get('evidence', [])
        bodies = [e for e in evidence if isinstance(e, dict)
                  and e.get('evidence_role') != 'code_locator']
        page_text_by_number = {page['page']: page['text'] for page in pages}
        if not bodies or not all(
                e.get('source_id') == source_id and
                exact_excerpt_on_page(e.get('excerpt'), page_text_by_number.get(e.get('page')))
                for e in bodies):
            return False
        code = item.get('code')
        return not code or any(re.search(r'(?<![\w-])' + re.escape(code) + r'(?![\w-])',
                                         page['text']) for page in pages)

    if not legacy_evidence_check_passed:
        return False
    return all(legacy_body_excerpt_results if legacy_body_excerpt_results is not None else ())


def _legacy_body_excerpt_results(item, pages, document):
    """Yield legacy literal excerpt results lazily, preserving all() short-circuit."""
    page_by_number = {page['page']: page['text'] for page in pages}
    for evidence in item.get('evidence', []):
        if isinstance(evidence, dict) and evidence.get('evidence_role') != 'code_locator':
            yield exact_source_excerpt(evidence, page_by_number.get(evidence.get('page')), document)
from progressive_official_attestation import verify_official_url_attestation
from progressive_dependencies import inspect_dependencies
from progressive_ocr import verify_derived_ocr, verify_reviewed_source_ocr
from progressive_typographic_equivalence import make_typographic_sample_reviewer
from progressive_ei_typographic_equivalence import make_ei_typographic_sample_reviewer
from progressive_to_equivalence import make_to_typographic_sample_reviewer
from progressive_uncoded_competency_wrap import make_uncoded_competency_literal_wrap_reviewer
from progressive_to_position import make_to_position_reviewer
from progressive_literal_attestation import verify_literal_attestation
from progressive_horizontal_typographic_equivalence import make_horizontal_typographic_sample_reviewer
from source_pdf_workspace import manifest_pdf_path

STAGES = ('EI', 'EF', 'EM')
UFS = ('AC', 'AL', 'AM', 'AP', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MG', 'MS',
       'MT', 'PA', 'PB', 'PE', 'PI', 'PR', 'RJ', 'RN', 'RO', 'RR', 'RS', 'SC', 'SE', 'SP', 'TO')


def make_typographic_reviewer(root, bundle=None, candidate_manifest_sha256=None, inventory=None):
    """Dispatch only explicitly supported proof versions; position remains separate."""
    reviewers = {
        'reviewed-line-wrap-spans/1': make_typographic_sample_reviewer(root),
        'reviewed-ei-line-wrap-spans/1': make_ei_typographic_sample_reviewer(root),
        'reviewed-soft-hyphen-spans/1': make_to_typographic_sample_reviewer(root),
        'preserved-uncoded-competency-line-wrap/1': make_uncoded_competency_literal_wrap_reviewer(root),
    }
    if isinstance(bundle, dict) and isinstance(bundle.get('items'), list):
        reviewers['reviewed-horizontal-line-wrap-spans/1'] = make_horizontal_typographic_sample_reviewer(
            root, bundle, candidate_manifest_sha256, inventory)
    def verify(item, source, sample):
        proof = sample.get('typographic_equivalence')
        version = proof.get('version') if isinstance(proof, dict) else None
        reviewer = reviewers.get(version) if isinstance(version, str) else None
        return bool(reviewer and reviewer(item, source, sample))
    return verify


def make_position_reviewer(root):
    """Dispatch the source-specific proof without weakening the generic gate."""
    to_reviewer = make_to_position_reviewer(root)
    def verify(item, source, sample):
        proof = sample.get('position_attestation')
        if isinstance(proof, dict) and 'version' in proof:
            if proof['version'] == 'to-multipage-position/1':
                return bool(to_reviewer(item, source, sample))
            return False
        return verify_literal_attestation(root, item, source, sample, position_only=True)
    return verify


def context_groups(items):
    """Report located context blocks without atomizing or rewriting stored text."""
    groups = collections.defaultdict(list)
    for item in items:
        if documentary_role(item) != 'context':
            continue
        locators = tuple(sorted(((e.get('page'), e.get('section') or '')
                                 for e in item.get('evidence', []) if isinstance(e, dict)), key=str))
        groups[(item.get('source_id'), locators)].append(item.get('id'))
    return [{'source_id': source_id, 'locators': list(locators), 'item_ids': ids}
            for (source_id, locators), ids in groups.items()]


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _digest(path):
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
    return value.hexdigest()


def _records_match_verified_shards(root, stored, bundle):
    """Compare parsed records, preserving each verified shard's original encoding.

    Producers can serialize numeric object keys in a different order from
    Python's JSON encoder. The artifact validator already checks shard bytes;
    comparing both parsed records in the same encoding binds evaluated objects
    to those verified bytes without expecting the encoders to match.
    """
    offsets = {'items': 0, 'relations': 0}
    from distribution import canonical
    for part in stored['parts']:
        kind = part['kind']
        records = bundle.get(kind, [])
        with gzip.open(root / part['path'], 'rb') as stream:
            for line in stream:
                offset = offsets[kind]
                if offset >= len(records) or canonical(json.loads(line)) != canonical(records[offset]):
                    return False
                offsets[kind] += 1
    return all(offsets[kind] == len(bundle.get(kind, [])) for kind in offsets)


def _official_url(value):
    if not isinstance(value, str) or not value.startswith('https://'):
        return False
    parsed = urlparse(value)
    host = (parsed.hostname or '').lower().rstrip('.')
    if host in {'gov.br', 'leg.br'} or host.endswith(('.gov.br', '.leg.br')):
        return True
    parts = [part for part in parsed.path.split('/') if part]
    return host == 'sites.google.com' and bool(parts and re.fullmatch(
        r'(?:[a-z0-9-]+\.)+(?:gov|leg)\.br', parts[0], re.IGNORECASE))


def _curricular_source(source):
    # Normative acts remain in the source/obligation inventory but do not create
    # a separate learning-census obligation in the progressive core.
    return (source.get('uf') in UFS and source.get('mandatory', True)
            and source.get('include_in_corpus', True)
            and source.get('organization_type') != 'non_component_normative'
            and (source.get('document_type') or source.get('doc_type')) not in
            {'ato_normativo', 'normativo', 'resolucao', 'parecer', 'norma_curricular', 'complemento_curricular'}
            and source.get('delivery_role') != 'complementary')


def _scope_inventory_missing(source, stage, component=None):
    stage_inventory = source.get('stage_component_inventory', {})
    declared = stage_inventory.get(stage) if isinstance(stage_inventory, dict) else None
    if component is None:
        noncomponent = source.get('stage_noncomponent_inventory', {})
        entries = noncomponent.get(stage) if isinstance(noncomponent, dict) else None
        explicit_noncomponent = isinstance(entries, list) and any(
            isinstance(row, dict) and row.get('component') is None
            and isinstance(row.get('label'), str) and row.get('label').strip()
            and row.get('source_id') == source.get('id')
            and row.get('artifact_sha256') == source.get('sha256')
            and type(row.get('page')) is int and row['page'] >= 1
            and isinstance(row.get('excerpt'), str) and row.get('excerpt').strip()
            for row in entries)
        censi = source.get('progressive_census')
        explicit_noncomponent = explicit_noncomponent or (isinstance(censi, list) and any(
            isinstance(census, dict) and census.get('stage') == stage
            and census.get('component') is None and census.get('artifact_sha256') == source.get('sha256')
            and isinstance(census.get('noncomponent_scope_label'), str)
            and census['noncomponent_scope_label'].strip() for census in censi))
        return not explicit_noncomponent
    if isinstance(declared, list) and declared and all(isinstance(component, str) and component for component in declared):
        return False
    components = source.get('components')
    if (len(source.get('stages', [])) == 1 and isinstance(components, list)
            and components and all(isinstance(component, str) and component.strip() for component in components)):
        return False
    # An intentionally non-component organizer needs an explicit inventory and
    # located primary evidence, rather than inferring "integrated" from no data.
    evidence = source.get('inventory_evidence', {})
    return not (declared == [] and source.get('organization_type') == 'integrated'
                and isinstance(evidence, dict) and evidence.get('source_id') == source.get('id')
                and evidence.get('artifact_sha256') == source.get('sha256')
                and type(evidence.get('page')) is int and evidence['page'] > 0
                and evidence.get('excerpt') and evidence.get('method'))


def core_scopes(inventory, required_ufs=UFS, required_stages=STAGES, additional_em_source_ids=()):
    """Scopes come from source declarations, never the successful extraction."""
    scopes = collections.defaultdict(set)
    additions = set(additional_em_source_ids)
    for source in inventory:
        curricular = _curricular_source(source)
        additional = (source.get('id') in additions and source.get('mandatory', True)
                      and source.get('include_in_corpus', True)
                      and (source.get('document_type') or source.get('doc_type')) == 'complemento_curricular')
        if (not curricular and not additional) or source.get('uf') not in required_ufs:
            continue
        for stage in source.get('stages', []):
            if stage not in required_stages or (not curricular and stage != 'EM'):
                continue
            stage_inventory = source.get('stage_component_inventory', {})
            stage_inventory = stage_inventory if isinstance(stage_inventory, dict) else {}
            components = stage_inventory.get(stage, source.get('components', [])
                                              if len(source.get('stages', [])) == 1 else [])
            for component in components or [None]:
                scopes[(source['uf'], stage, component)].add(source['id'])
            noncomponent = source.get('stage_noncomponent_inventory', {})
            entries = noncomponent.get(stage) if isinstance(noncomponent, dict) else None
            if isinstance(entries, list) and any(
                    isinstance(row, dict) and row.get('component') is None
                    and isinstance(row.get('label'), str) and row.get('label').strip()
                    and row.get('source_id') == source.get('id')
                    and row.get('artifact_sha256') == source.get('sha256')
                    and type(row.get('page')) is int and row['page'] >= 1
                    and isinstance(row.get('excerpt'), str) and row.get('excerpt').strip()
                    for row in entries):
                scopes[(source['uf'], stage, None)].add(source['id'])
            censi = source.get('progressive_census')
            if isinstance(censi, list) and any(
                    isinstance(census, dict) and census.get('stage') == stage
                    and census.get('component') is None
                    and census.get('artifact_sha256') == source.get('sha256')
                    and isinstance(census.get('noncomponent_scope_label'), str)
                    and census['noncomponent_scope_label'].strip() for census in censi):
                scopes[(source['uf'], stage, None)].add(source['id'])
    # A missing entire UF/stage must stay visible even with no source declaration.
    for uf in required_ufs:
        for stage in required_stages:
            if not any(key[:2] == (uf, stage) for key in scopes):
                scopes[(uf, stage, None)] = set()
    return scopes


def _item_scopes(item):
    return {(item.get('uf'), p.get('stage'), p.get('component') or p.get('area'))
            for p in item.get('positions', []) if isinstance(p, dict)}


def _scope_key(scope):
    """Compare display labels by Unicode/case/spacing only, never by code.

    The original label remains in the report and documentary proofs. Accents,
    punctuation, word order and singular/plural are deliberately preserved.
    """
    uf, stage, component = scope
    if isinstance(component, str):
        component = ' '.join(unicodedata.normalize('NFC', component).split()).casefold()
    return uf, stage, component


def _eligible_learning(item):
    return (documentary_role(item) == 'learning'
            and item.get('publication_status') not in {'rejected', 'withdrawn'}
            and item.get('technical_validation_status') not in {'invalid', 'failed', 'rejected'})


def inspect_progressive(bundle, inventory, required_ufs=UFS, literal_reviewer=None, census_evidence_reviewer=None,
                        dependency_target_reviewer=None, dependency_evidence_reviewer=None, ocr_evidence_reviewer=None,
                        typographic_sample_reviewer=None, literal_attestation_reviewer=None, position_reviewer=None,
                        scoped_alias_reviewer=None, required_stages=STAGES, source_scope_exclusions=(),
                        se_position_reviewer=None, se_transcription_reviewer=None,
                        se_selected_for_coverage=None,
                        additional_em_source_ids=(), profile='progressive', canonical_bncc_reviewer=None,
                        page_transcription_reviewer=None):
    """Pure scope/sample/identity checks, also used by isolated negative controls."""
    if profile not in ('progressive', 'progressive-em'):
        raise ValueError('Unsupported progressive inspection profile')
    em_mvp = profile == 'progressive-em'
    if em_mvp and tuple(required_stages) != ('EM',):
        raise ValueError('EM MVP policy requires the explicit EM scope')
    if canonical_bncc_reviewer is not None and not em_mvp:
        raise ValueError('Canonical BNCC reuse requires progressive-em')
    items = bundle.get('items', [])
    sources = {source.get('id'): source for source in bundle.get('sources', [])}
    by_id = collections.defaultdict(list)
    errors, pending = [], []
    for item in items:
        by_id[item.get('id')].append(item)
        source = sources.get(item.get('source_id'))
        if not source or source.get('uf') != item.get('uf'):
            errors.append({'item_id': item.get('id'), 'issue': 'source_uf_mismatch'})
        if (item.get('critical_errors') or item.get('synthetic') or item.get('is_fixture')
                or item.get('technical_validation_status') in {'invalid', 'failed', 'rejected'}):
            errors.append({'item_id': item.get('id'), 'issue': 'critical_or_synthetic_record'})
        if any(e.get('source_id') not in sources or (not e.get('page') and not e.get('section'))
               for e in item.get('evidence', []) if isinstance(e, dict)):
            errors.append({'item_id': item.get('id'), 'issue': 'invalid_evidence_locator'})
        if source and any(p.get('stage') not in source.get('stages', [])
                          for p in item.get('positions', []) if isinstance(p, dict)):
            errors.append({'item_id': item.get('id'), 'issue': 'source_stage_mismatch'})
        if item.get('extraction_flags'):
            pending.append({'item_id': item.get('id'), 'issue': 'extraction_flags',
                            'details': item['extraction_flags']})
    for item_id, records in by_id.items():
        if len(records) != 1:
            errors.append({'item_id': item_id, 'issue': 'duplicate_item_id'})
    for row in bundle.get('coverage', []):
        if row.get('critical_errors'):
            errors.append({'uf': row.get('uf'), 'stage': row.get('stage'),
                           'component': row.get('component'), 'issue': 'coverage_critical_errors'})
        if row.get('pending'):
            pending.append({'uf': row.get('uf'), 'stage': row.get('stage'),
                            'component': row.get('component'), 'issue': 'documentary_pending',
                            'details': row['pending']})

    # A current inventory label must not silently remove a published source
    # from the beta core. In particular, ``delivery_role=complementary`` only
    # applies after that metadata is present in the immutable candidate too.
    # Keep mismatched sources in the evaluated core until the identity error is
    # resolved, so their samples cannot disappear as a side effect of drift.
    scope_inventory = []
    inventory_by_id = {source['id']: source for source in inventory}
    for source_id in sorted(set(sources) | set(inventory_by_id), key=lambda value: str(value)):
        published = sources.get(source_id)
        current = inventory_by_id.get(source_id)
        published_role = published.get('delivery_role') if published else None
        current_role = current.get('delivery_role') if current else None
        if published is None or current is None:
            if published_role == 'complementary' or current_role == 'complementary':
                errors.append({'source_id': source_id, 'issue': 'source_delivery_role_inventory_mismatch'})
            continue
        if published_role != current_role:
            errors.append({'source_id': source_id, 'issue': 'source_delivery_role_inventory_mismatch',
                           'candidate_delivery_role': published_role,
                           'inventory_delivery_role': current_role})
    for current in inventory:
        published = sources.get(current['id'])
        if published and published.get('delivery_role') != current.get('delivery_role'):
            scope_inventory.append({**current, 'delivery_role': '__unbound_delivery_role__'})
        else:
            scope_inventory.append(current)
    if not required_stages or len(set(required_stages)) != len(required_stages) or any(stage not in STAGES for stage in required_stages):
        raise ValueError('Invalid required delivery stages')
    if (source_scope_exclusions or additional_em_source_ids) and tuple(required_stages) != ('EM',):
        raise ValueError('FGB source partition requires the explicit EM delivery profile')
    full_scopes = core_scopes(scope_inventory, required_ufs, STAGES, additional_em_source_ids)
    scopes = core_scopes(scope_inventory, required_ufs, required_stages, additional_em_source_ids)
    em_envelope = {key: set(value) for key, value in scopes.items()}
    excluded = set()
    for declaration in source_scope_exclusions:
        if (not isinstance(declaration, dict) or set(declaration) != {'uf', 'stage', 'component', 'source_id'} or
                declaration['stage'] != 'EM'):
            raise ValueError('Invalid FGB source/component exclusion')
        key = (declaration['uf'], declaration['stage'], declaration['component'])
        sid = declaration['source_id']
        identity = (sid, key)
        if identity in excluded or sid not in scopes.get(key, set()):
            raise ValueError('Unknown or duplicate FGB source/component exclusion')
        excluded.add(identity)
        scopes[key].remove(sid)
    if excluded:
        scopes = {key: value for key, value in scopes.items() if value}
        for uf in required_ufs:
            if not any(key[:2] == (uf, 'EM') for key in scopes):
                # Documentary exclusion must not make a UF vacuously ready.
                scopes[(uf, 'EM', None)] = set()
    excluded_sample_keys = {(sid, _scope_key(key)) for sid, key in excluded}
    # Distinct declarations from one source must not share one proof merely
    # because their display labels compare equal after Unicode/case folding.
    source_scope_labels = collections.defaultdict(set)
    for scope, source_ids in scopes.items():
        for source_id in source_ids:
            source_scope_labels[(source_id, _scope_key(scope))].add(scope[2])
    ambiguous_scopes = {key for key, labels in source_scope_labels.items() if len(labels) > 1}
    def item_scopes(item):
        """Keep original fields intact; a reviewed alias only changes scope assignment."""
        original = _item_scopes(item)
        source = sources.get(item.get('source_id'))
        current = inventory_by_id.get(item.get('source_id'))
        if not scoped_alias_reviewer or not source or not current:
            return original
        assignment = scoped_alias_reviewer(item, source)
        if not assignment:
            return original
        if (isinstance(assignment, tuple) and len(assignment) == 2
                and all(isinstance(value, str) and value.strip() for value in assignment)):
            stage, component = assignment
        elif isinstance(assignment, str) and assignment.strip():
            # The original RR/EI reviewer returned only a component label.
            stage, component = 'EI', assignment
        else:
            return original
        # Reviewed assignments may reinterpret a component label, but may not
        # move a learning record across curricular stages.
        if stage not in {scope[1] for scope in original}:
            return original
        # An interpretation cannot introduce a scope absent from the source's
        # explicit inventory or bridge an ambiguous normalized declaration.
        target = (item.get('uf'), stage, component)
        if (item.get('source_id') not in scopes.get(target, set()) or
                (item.get('source_id'), _scope_key(target)) in ambiguous_scopes):
            return original
        return {target}
    core_source_ids = set().union(*scopes.values())
    valid_sample_keys = set()
    sample_revalidations = []
    supplemental_manual_samples = []
    verification = bundle.get('verification', {})
    sample_value = verification.get('samples', []) if isinstance(verification, dict) else []
    samples = sample_value if isinstance(sample_value, list) else []
    for sample in samples:
        issue = None
        if not isinstance(sample, dict):
            errors.append({'issue': 'invalid_sample'})
            continue
        if sample.get('stage') in STAGES and sample['stage'] not in required_stages:
            pending.append({'item_id': sample.get('item_id'), 'source_id': sample.get('source_id'),
                            'stage': sample['stage'], 'issue': 'sample_outside_delivery_stages'})
            continue
        sample_key = (sample.get('uf'), sample.get('stage'), sample.get('component'))
        if (sample.get('source_id'), _scope_key(sample_key)) in excluded_sample_keys:
            pending.append({'item_id': sample.get('item_id'), 'source_id': sample.get('source_id'),
                            'uf': sample.get('uf'), 'stage': sample.get('stage'),
                            'component': sample.get('component'), 'issue': 'sample_outside_reviewed_fgb_partition'})
            continue
        sample_source = sources.get(sample.get('source_id'))
        if sample_source is not None:
            deferred_ids, deferred_issues = verified_deferred_census_ids(
                sample_source, sample.get('stage'), sample.get('component'), census_evidence_reviewer)
            deferred_censuses = [c for c in sample_source.get('progressive_census', [])
                                 if isinstance(c, dict) and c.get('stage') == sample.get('stage')
                                 and c.get('component') == sample.get('component')]
            deferred_units = deferred_censuses[0].get('deferred_units', []) if len(deferred_censuses) == 1 else []
            item_records = by_id.get(sample.get('item_id'), [])
            deferred_unit_matches = [unit for unit in deferred_units if isinstance(unit, dict)
                                     and sample.get('item_id') in unit.get('item_ids', [])
                                     and type(sample.get('page')) is int
                                     and type(unit.get('page_start')) is int
                                     and type(unit.get('page_end')) is int
                                     and unit['page_start'] <= sample['page'] <= unit['page_end']]
            is_core_unit_record = any(isinstance(unit, dict)
                                      and sample.get('item_id') in unit.get('item_ids', [])
                                      for census in deferred_censuses
                                      for unit in census.get('units', []))
            if (not deferred_issues and sample.get('item_id') in deferred_ids
                    and len(item_records) == 1 and len(deferred_unit_matches) == 1
                    and not is_core_unit_record
                    and sample_source.get('sha256') == sample.get('artifact_sha256')
                    and item_records[0].get('source_id') == sample.get('source_id')
                    and sample.get('code') == item_records[0].get('code')
                    and any(isinstance(e, dict) and e.get('source_id') == sample.get('source_id')
                            and e.get('page') == sample.get('page') for e in item_records[0].get('evidence', []))):
                pending.append({'item_id': sample.get('item_id'), 'source_id': sample.get('source_id'),
                                'stage': sample.get('stage'), 'component': sample.get('component'),
                                'issue': 'sample_deferred_to_later_batch',
                                'reason': deferred_unit_matches[0].get('reason'),
                                'policy_reference': deferred_unit_matches[0].get('policy_reference')})
                continue
        if sample.get('source_id') in sources and sample['source_id'] not in core_source_ids:
            pending.append({'item_id': sample.get('item_id'), 'source_id': sample['source_id'],
                            'issue': 'sample_outside_functional_core',
                            'literal_text_in_page': sample.get('literal_text_in_page')})
            continue
        matches = by_id.get(sample.get('item_id'), [])
        source = sources.get(sample.get('source_id'))
        if len(matches) != 1 or source is None:
            issue = 'sample_item_or_source_missing'
        else:
            item = matches[0]
            if not _eligible_learning(item):
                pending.append({'item_id': item['id'], 'issue': 'context_sample_outside_functional_core'})
                continue
            key = (sample.get('uf'), sample.get('stage'), sample.get('component'))
            attested = (sample.get('literal_text_in_page') is True
                        and literal_attestation_reviewer is not None
                        and literal_attestation_reviewer(item, source, sample))
            typographic_attested = (sample.get('literal_text_in_page') is False
                                    and 'typographic_equivalence' in sample
                                    and typographic_sample_reviewer is not None
                                    and typographic_sample_reviewer(item, source, sample))
            se_transcription_attested = (sample.get('literal_text_in_page') is False
                                         and se_transcription_reviewer is not None
                                         and se_transcription_reviewer(item, source, sample))
            page_transcription_attested = (em_mvp and sample.get('literal_text_in_page') is False
                                           and page_transcription_reviewer is not None
                                           and page_transcription_reviewer(item, source, sample))
            # Typography proof establishes the approved lexical transform;
            # it must not replace independent documentary scope evidence.
            assigned_scopes = item_scopes(item)
            resolved_sample_scope = None
            if assigned_scopes != _item_scopes(item) and len(assigned_scopes) == 1:
                resolved = next(iter(assigned_scopes))
                if resolved[:2] == (sample.get('uf'), sample.get('stage')):
                    resolved_sample_scope = (resolved[1], resolved[2])
            position_claim_valid = (not em_mvp and ((position_reviewer is not None and position_reviewer(item, source, sample))
                                    or (se_position_reviewer is not None
                                        and se_position_reviewer(item, source, sample))
                                    or census_attests_sample_position(
                                        source, item, sample, resolved_sample_scope,
                                        scoped_alias_reviewer)))
            canonical_sample = sample
            if (em_mvp and canonical_bncc_reviewer is not None
                    and not any(field in sample for field in
                                ('canonical_bncc_reuse', 'literal_attestation', 'typographic_equivalence'))):
                prepare = getattr(canonical_bncc_reviewer, 'prepare_native_reuse', None)
                declaration = prepare(item, source, sample) if prepare else None
                if declaration:
                    # Evaluate a proposed binding without rewriting historical
                    # samples. The new report records its national text origin.
                    canonical_sample = {**sample, 'canonical_bncc_reuse': declaration,
                                        'literal_text_in_page': False}
            canonical_attested = bool(em_mvp and canonical_bncc_reviewer is not None
                                      and canonical_bncc_reviewer(item, source, canonical_sample))
            if em_mvp and 'position_attestation' in sample:
                pending.append({'item_id': item['id'], 'issue': 'detailed_position_deferred_for_em_mvp'})
            # The sampled page must carry an actual documentary fragment. An
            # empty excerpt is accepted as a substring of every PDF page by
            # generic literal matching and cannot locate the sampled learning.
            evidence_pages = {e.get('page') for e in item.get('evidence', [])
                              if isinstance(e, dict) and e.get('source_id') == item.get('source_id')
                              and isinstance(e.get('excerpt'), str) and e['excerpt'].strip()
                              and (e.get('evidence_role') != 'code_locator' or
                                   (item.get('code') and re.sub(r'\s+', '', e['excerpt']) ==
                                    re.sub(r'\s+', '', item['code'])))}
            if (sample.get('source_id') != item.get('source_id') or sample.get('uf') != item.get('uf')
                    or 'code' not in sample or sample['code'] != item.get('code')
                    or not _sha(source.get('sha256')) or sample.get('artifact_sha256') != source['sha256']
                    or type(sample.get('page')) is not int or sample['page'] < 1
                    or sample['page'] not in evidence_pages or
                    _scope_key(key) not in {_scope_key(scope) for scope in _item_scopes(item)}):
                issue = 'sample_anchor_mismatch'
            elif em_mvp and 'canonical_bncc_reuse' in sample and not canonical_attested:
                issue = 'sample_canonical_bncc_reuse_invalid'
            elif canonical_attested:
                if (not _sha(sample.get('text_sha256')) or
                        sample['text_sha256'] != hashlib.sha256(item['text'].encode()).hexdigest()):
                    issue = 'sample_text_hash_mismatch'
                else:
                    resolved_key = next(iter(item_scopes(item))) if item_scopes(item) != _item_scopes(item) else key
                    # This general EM route follows ordinary anchored-sample
                    # census membership/stratum checks, not the SE-only sidecar
                    # selector used by historical visual attestations.
                    valid_sample_keys.add((item['id'], _scope_key(resolved_key)))
                    sample_revalidations.append({'item_id': item['id'], 'artifact_sha256': source['sha256'],
                        'text_sha256': sample['text_sha256'], 'method': 'national-bncc-reference/1',
                        'text_origin': 'national_canonical', 'counts_for_stratum_coverage': True,
                        'canonical_bncc_reuse': canonical_sample.get('canonical_bncc_reuse')})
            elif 'typographic_equivalence' in sample and sample.get('literal_text_in_page') is not False:
                # An asserted literal success must never bypass a declared
                # non-literal typographic proof, even when the text hash agrees.
                issue = 'sample_typographic_literal_conflict'
            elif 'literal_attestation' in sample and not attested:
                # Do not silently ignore a declared, stale or invalid proof.
                # Literal PDF fallback is available when no proof is supplied.
                issue = 'sample_literal_attestation_invalid'
            elif not em_mvp and 'position_attestation' in sample and not position_claim_valid:
                issue = 'sample_position_attestation_invalid'
            elif not em_mvp and not attested and not position_claim_valid:
                # Text/code literal checks alone do not establish which source
                # heading or table cell governs the item's declared position.
                issue = 'sample_position_unverified'
            elif not attested and not (em_mvp and sample.get('literal_text_in_page') is True
                                       and exact_sample_fragments(item) and literal_reviewer is not None
                                       and literal_reviewer(item, source)) and any(('ocr_reference_path' in e or 'ocr' in str(e.get('method', '')).lower())
                     and (ocr_evidence_reviewer is None or not ocr_evidence_reviewer(item, source, e))
                     for e in item.get('evidence', []) if isinstance(e, dict)):
                issue = 'sample_ocr_provenance_or_geometry_unverified'
            elif sample.get('literal_text_in_page') is not True:
                # Corrected line-wrap text is explicitly non-literal. It is
                # accepted only through its independently reviewed, pinned
                # per-span proof; ordinary failed literal samples stay failed.
                if typographic_attested or se_transcription_attested or page_transcription_attested:
                    resolved_key = next(iter(item_scopes(item))) if item_scopes(item) != _item_scopes(item) else key
                    selected_for_coverage = (True if page_transcription_attested else
                                             (se_selected_for_coverage is None
                                              or se_selected_for_coverage(item, source, sample)))
                    if selected_for_coverage:
                        valid_sample_keys.add((item['id'], _scope_key(resolved_key)))
                    else:
                        supplemental_manual_samples.append({'item_id': item['id'], 'scope': list(resolved_key),
                                                             'issue': 'supplemental_manual_not_for_stratum_coverage'})
                    sample_revalidations.append({'item_id': item['id'], 'artifact_sha256': source['sha256'],
                        'text_sha256': sample.get('text_sha256'),
                        'method': ('reviewed-source-visual-transcription' if se_transcription_attested
                                   else 'reviewed-progressive-em-page-transcription' if page_transcription_attested
                                   else 'reviewed-typographic-span-equivalence'),
                        'counts_for_stratum_coverage': selected_for_coverage,
                        **({'page_transcription_proof': page_transcription_reviewer.summary_for(item, source, sample)}
                           if page_transcription_attested and callable(getattr(page_transcription_reviewer, 'summary_for', None))
                           else {})})
                else:
                    issue = 'sample_literal_failure'
            elif sample.get('text_sha256') is not None and (
                    not _sha(sample['text_sha256']) or
                    sample['text_sha256'] != hashlib.sha256(item['text'].encode()).hexdigest()):
                issue = 'sample_text_hash_mismatch'
            elif not exact_sample_fragments(item):
                issue = 'sample_text_binding_missing'
            elif not attested and (literal_reviewer is None or not literal_reviewer(item, source)):
                # A hash binds the sample to the current string; it does not
                # prove that the literal assertion was made about those bytes.
                # Recheck the source evidence even when a hash is present.
                issue = 'sample_text_binding_missing'
            else:
                resolved_key = next(iter(item_scopes(item))) if item_scopes(item) != _item_scopes(item) else key
                valid_sample_keys.add((item['id'], _scope_key(resolved_key)))
                sample_revalidations.append({'item_id': item['id'], 'artifact_sha256': source['sha256'],
                    'text_sha256': hashlib.sha256(item['text'].encode()).hexdigest(),
                    'method': ('independent-primary-region-visual-v1' if attested
                               else 'current-primary-pdf-evidence-check')})
        if issue:
            errors.append({'item_id': sample.get('item_id'), 'issue': issue})

    scoped_items = collections.defaultdict(list)
    stage_items = collections.defaultdict(list)
    for item in items:
        if not _eligible_learning(item):
            continue
        seen_stages = set()
        # A record may repeat an equivalent display label in multiple
        # positions; count that record once for its normalized scope.
        for item_scope in {_scope_key(scope) for scope in item_scopes(item)}:
            scoped_items[item_scope].append(item)
            if item_scope[:2] not in seen_stages:
                stage_items[item_scope[:2]].append(item)
                seen_stages.add(item_scope[:2])
    rows = []
    for key, source_ids in sorted(scopes.items(), key=lambda entry: str(entry[0])):
        normalized_key = _scope_key(key)
        candidates = stage_items[key[:2]] if key[2] is None else scoped_items[normalized_key]
        if key[2] is None:
            explicit_noncomponent_sources = {source_id for source_id in source_ids
                if ((isinstance(inventory_by_id[source_id].get('stage_noncomponent_inventory'), dict)
                     and isinstance(inventory_by_id[source_id]['stage_noncomponent_inventory'].get(key[1]), list))
                    or any(isinstance(census, dict) and census.get('stage') == key[1]
                           and census.get('component') is None
                           and isinstance(census.get('noncomponent_scope_label'), str)
                           for census in inventory_by_id[source_id].get('progressive_census', [])))}
            if explicit_noncomponent_sources:
                candidates = [item for item in candidates
                              if item.get('source_id') not in explicit_noncomponent_sources
                              or any(scope[:2] == key[:2] and scope[2] is None
                                     for scope in item_scopes(item))]
        relevant_all = [item for item in candidates if item.get('source_id') in source_ids]
        deferred_by_source = {}
        for source_id in source_ids:
            deferred_ids, deferred_issues = verified_deferred_census_ids(
                inventory_by_id[source_id], key[1], key[2], census_evidence_reviewer)
            if not deferred_issues:
                deferred_by_source[source_id] = deferred_ids
                if deferred_ids:
                    source_censuses = [c for c in inventory_by_id[source_id].get('progressive_census', [])
                                       if isinstance(c, dict) and c.get('stage') == key[1]
                                       and c.get('component') == key[2]]
                    for unit in source_censuses[0].get('deferred_units', []) if len(source_censuses) == 1 else []:
                        pending.append({'source_id': source_id, 'uf': key[0], 'stage': key[1],
                                        'component': key[2], 'issue': 'learning_deferred_to_later_batch',
                                        'unit': unit.get('label'),
                                        'learning_count': unit.get('expected_learning_count'),
                                        'reason': unit.get('reason'),
                                        'policy_reference': unit.get('policy_reference')})
        relevant = [item for item in relevant_all
                    if item.get('id') not in deferred_by_source.get(item.get('source_id'), set())]
        sampled = any((item['id'], _scope_key(scope)) in valid_sample_keys for item in relevant
                      for scope in item_scopes(item)
                      if scope[:2] == key[:2] and (key[2] is None or _scope_key(scope) == normalized_key))
        issues = []
        # Critical source findings apply to every declared core scope of that
        # source, even when the affected item is not present in a candidate.
        # A source-wide finding must not leave a misleading ready scope while
        # a separate global identity check happens to fail.
        critical_source_ids = sorted(source_id for source_id in source_ids
            if inventory_by_id[source_id].get('critical_errors') or
               sources.get(source_id, {}).get('critical_errors'))
        if critical_source_ids:
            issues.append('source_critical_errors')
        if any((source_id, normalized_key) in ambiguous_scopes for source_id in source_ids):
            issues.append('ambiguous_component_inventory')
        if not source_ids or any(_scope_inventory_missing(inventory_by_id[source_id], key[1], key[2]) for source_id in source_ids):
            issues.append('curricular_scope_inventory_missing')
        if not relevant:
            issues.append('structured_learning_missing')
        if not sampled:
            issues.append('anchored_literal_sample_missing')
        # A shared UF/stage/component is not evidence that every mandatory
        # source declaring it contributed its own curriculum. Keep missing
        # sources visible even when another source has a valid sample.
        missing_learning_sources = sorted(source_id for source_id in source_ids
            if not any(item.get('source_id') == source_id for item in relevant))
        missing_sample_sources = sorted(source_id for source_id in source_ids
            if not any(item.get('source_id') == source_id and
                       any((item['id'], _scope_key(scope)) in valid_sample_keys
                           for scope in item_scopes(item)
                           if scope[:2] == key[:2] and (key[2] is None or _scope_key(scope) == normalized_key))
                       for item in relevant))
        if missing_learning_sources:
            issues.append('source_structured_learning_missing')
        if missing_sample_sources:
            issues.append('source_anchored_literal_sample_missing')
        census_issues = {}
        for source_id in source_ids:
            source_items = [item for item in relevant_all if item.get('source_id') == source_id]
            sampled_ids = {item['id'] for item in source_items
                           if any((item['id'], _scope_key(scope)) in valid_sample_keys
                                  for scope in item_scopes(item)
                                  if scope[:2] == key[:2] and (key[2] is None or _scope_key(scope) == normalized_key))}
            failures = validate_scope_census(inventory_by_id[source_id], key[1], key[2],
                                             source_items, sampled_ids, census_evidence_reviewer)
            if failures:
                census_issues[source_id] = failures
        if census_issues:
            issues.append('independent_source_census_incomplete')
        item_ids = {item['id'] for item in relevant}
        if any(error.get('item_id') in item_ids or
               _scope_key((error.get('uf'), error.get('stage'), error.get('component'))) == normalized_key for error in errors):
            issues.append('critical_record_or_sample_error')
        rows.append({'uf': key[0], 'stage': key[1], 'component': key[2],
                     'source_ids': sorted(source_ids), 'item_count': len(relevant),
                     'critical_source_ids': critical_source_ids,
                     'missing_learning_source_ids': missing_learning_sources,
                     'missing_sample_source_ids': missing_sample_sources,
                     'census_issues': census_issues,
                     'sampled': sampled, 'progressive_ready': not issues,
                     'issues': issues})
    deferred_dependencies = []
    dependency_issues = inspect_dependencies(inventory, bundle.get('sources', []), required_ufs, full_scopes,
                                             dependency_target_reviewer, dependency_evidence_reviewer,
                                             required_stages if tuple(required_stages) != STAGES else None,
                                             deferred_dependencies)
    for row in rows:
        relevant_dependencies = [issue for issue in dependency_issues if issue['uf'] == row['uf']
                                 and (not issue.get('affected_scopes') or any(
                                     scope['stage'] == row['stage'] and scope['component'] == row['component']
                                     for scope in issue['affected_scopes']))]
        if relevant_dependencies:
            row['progressive_ready'] = False
            row['issues'].append('documentary_dependency_review_or_proof_missing')
    errors.extend(dependency_issues)
    coverage = [{'uf': uf,
                 'progressive_ready': all(row['progressive_ready'] for row in rows if row['uf'] == uf),
                 'integral_acceptance': False} for uf in required_ufs]
    result = {'passed': not errors and all(row['progressive_ready'] for row in rows),
            'scope_readiness': rows, 'coverage': coverage, 'errors': errors, 'pending': pending,
            'samples': len(samples), 'sample_revalidations': sample_revalidations,
            'supplemental_manual_samples': supplemental_manual_samples,
            'progressive_ready_scopes': sum(row['progressive_ready'] for row in rows),
            'required_scopes': len(rows), 'ufs_progressive_ready': sum(row['progressive_ready'] for row in coverage),
            'ufs_required': len(required_ufs)}
    if em_mvp:
        result['position_policy'] = {'version': 'em-mvp-documentary-location/1',
            'detailed_position_required': False, 'scope_assignment_required': True,
            'documentary_source_anchor_required': True,
            'deferred_fields': ['local_year', 'semester', 'row', 'cell_ordinal', 'bbox']}
        result['canonical_bncc_reused_samples'] = sum(
            row.get('method') == 'national-bncc-reference/1' for row in sample_revalidations)
    if tuple(required_stages) != STAGES:
        result.update(em_envelope_required_scopes=len(em_envelope),
                      em_envelope_source_declarations=sum(len(value) for value in em_envelope.values()),
                      fgb_required_source_declarations=sum(len(value) for value in scopes.values()),
                      deferred_fgb_source_scopes=list(source_scope_exclusions),
                      additional_fgb_sources=sorted(additional_em_source_ids),
                      required_stages=list(required_stages),
                      deferred_stages=[stage for stage in STAGES if stage not in required_stages],
                      deferred_scopes=[{'uf': key[0], 'stage': key[1], 'component': key[2],
                                        'source_ids': sorted(source_ids)}
                                       for key, source_ids in sorted(full_scopes.items(), key=lambda entry: str(entry[0]))
                                       if key[1] not in required_stages],
                      deferred_dependencies=deferred_dependencies)
    return result


def evaluate_progressive(bundle, path, inventory, root, required_ufs=UFS, profile='progressive',
                         delivery_scope_path=None, delivery_scope_sha256=None,
                         canonical_portability_receipt_path=None,
                         canonical_portability_receipt_sha256=None,
                         source_workcopy_proof_path=None,
                         source_workcopy_proof_sha256=None,
                         source_workcopy_set_path=None,
                         source_workcopy_set_sha256=None,
                         page_transcription_set_path=None,
                         page_transcription_set_sha256=None):
    """Verify functional data and provenance without regenerating extraction caches."""
    root, path = Path(root).resolve(), Path(path).resolve()
    if profile not in ('progressive', 'progressive-em'):
        raise ValueError('Unknown progressive delivery profile')
    required_stages = ('EM',) if profile == 'progressive-em' else STAGES
    if profile != 'progressive-em' and (delivery_scope_path is not None or delivery_scope_sha256 is not None):
        raise ValueError('Delivery scope review requires progressive-em')
    if profile != 'progressive-em' and (canonical_portability_receipt_path is not None
                                        or canonical_portability_receipt_sha256 is not None):
        raise ValueError('Canonical portability receipt requires progressive-em')
    if bool(canonical_portability_receipt_path) != bool(canonical_portability_receipt_sha256):
        raise ValueError('Canonical portability receipt path and SHA-256 must be supplied together')
    if bool(source_workcopy_proof_path) != bool(source_workcopy_proof_sha256):
        raise ValueError('Source workcopy proof path and SHA-256 must be supplied together')
    if bool(source_workcopy_set_path) != bool(source_workcopy_set_sha256):
        raise ValueError('Source workcopy set path and SHA-256 must be supplied together')
    if bool(page_transcription_set_path) != bool(page_transcription_set_sha256):
        raise ValueError('Page transcription set path and SHA-256 must be supplied together')
    if page_transcription_set_path is not None and profile != 'progressive-em':
        raise ValueError('Page transcription proof set requires progressive-em')
    if page_transcription_set_path is not None and source_workcopy_set_path is None:
        raise ValueError('Page transcription proof set requires the verified source-workcopy set /3')
    if source_workcopy_set_path is not None and profile != 'progressive-em':
        raise ValueError('Source workcopy set /3 requires progressive-em')
    if profile != 'progressive-em' and (source_workcopy_proof_path is not None
                                        or source_workcopy_proof_sha256 is not None):
        raise ValueError('Source workcopy proof requires progressive-em')
    if source_workcopy_proof_path is not None and canonical_portability_receipt_path is None:
        raise ValueError('Source workcopy proof opt-in requires combined receipt /2 or /3')
    combined_receipt_hint = None
    combined_workcopy_required = False
    workcopy_ref = ({'path': source_workcopy_proof_path, 'sha256': source_workcopy_proof_sha256}
                    if source_workcopy_proof_path is not None else None)
    workcopy_registry = None
    if source_workcopy_set_path is not None:
        from progressive_em_workcopy_set import VerifiedWorkcopyRegistry, gate_runtime_pin
        manifest_relative = str(path.relative_to(root))
        required_pdf_sources = sorted({source.get('id') for source in bundle.get('sources', [])
                                       if isinstance(source, dict) and 'EM' in source.get('stages', [])})
        workcopy_registry = VerifiedWorkcopyRegistry(
            root, {'path': source_workcopy_set_path, 'sha256': source_workcopy_set_sha256},
            manifest_path=manifest_relative, manifest_sha256=_digest(path),
            publication=bundle.get('id'), sources=bundle.get('sources', []),
            required_source_ids=required_pdf_sources, expected_gate_runtime=gate_runtime_pin(root),
            expected_owner_uid=os.getuid())
        set_rs_ref = workcopy_registry.proof_ref_for('rs-rcg-em') if 'rs-rcg-em' in workcopy_registry.source_ids else None
        if source_workcopy_proof_path is not None and workcopy_ref != set_rs_ref:
            raise ValueError('Separate RS workcopy proof differs from the pinned source set')
        if workcopy_ref is None and canonical_portability_receipt_path is not None:
            workcopy_ref = set_rs_ref
    if canonical_portability_receipt_path is not None:
        from progressive_em_canonical import _load_pinned_json_strict, COMBINED_PORTABILITY_SCHEMAS
        _, combined_receipt_hint = _load_pinned_json_strict(
            root, canonical_portability_receipt_path, canonical_portability_receipt_sha256,
            8 * 1024 * 1024)
        from progressive_em_workcopy import validate_gate_workcopy_optin
        validate_gate_workcopy_optin(profile,
            {'path': canonical_portability_receipt_path,
             'sha256': canonical_portability_receipt_sha256}, workcopy_ref, combined_receipt_hint)
        if combined_receipt_hint.get('schema') in COMBINED_PORTABILITY_SCHEMAS:
            combined_workcopy_required = True
    checks = []

    def add(check_id, passed, details, evidence):
        checks.append({'id': check_id, 'status': 'passed' if passed else 'failed',
                       'details': details, 'evidence': evidence})

    artifact_verified = False
    try:
        if not path.is_relative_to(root):
            raise ValueError('Bundle must be inside project root')
        expected = path.with_suffix(path.suffix + '.sha256').read_text().split()[0]
        if expected != _digest(path):
            raise ValueError('Artifact checksum mismatch')
        raw = path.read_bytes()
        stored = json.loads(gzip.decompress(raw) if path.suffix == '.gz' else raw)
        if stored.get('format') == 'curriculos-abertos/sharded-v1':
            validate_artifact(root, path)
            metadata = {key: value for key, value in bundle.items() if key not in ('items', 'relations')}
            if metadata != stored or not _records_match_verified_shards(root, stored, bundle):
                raise ValueError('Evaluated records differ from the pinned sharded artifact')
        elif stored != bundle:
            raise ValueError('Evaluated bundle differs from the pinned artifact')
        schema = validators(root, bundle['schema_version'])
        for kind, key in [('Source', 'sources'), ('Learning', 'items'), ('Relation', 'relations')]:
            for record in bundle.get(key, []):
                schema[kind].validate(record)
                if contains_nul(record):
                    raise ValueError('Unresolved NUL in record')
        add('ING-04/OPS-02', True, {'artifact_sha256': _digest(path)}, str(path.relative_to(root)))
        artifact_verified = True
    except Exception as error:
        add('ING-04/OPS-02', False, {'error': str(error)}, 'bundle/schema/checksums')

    source_map = {source['id']: source for source in bundle.get('sources', [])}
    inventory_map = {source['id']: source for source in inventory}
    identities = []
    if len(source_map) != len(bundle.get('sources', [])):
        identities.append({'issue': 'duplicate_source_id'})
    if len(inventory_map) != len(inventory):
        identities.append({'issue': 'duplicate_inventory_source_id'})
    for source in source_map.values():
        if source.get('critical_errors'):
            identities.append({'source_id': source['id'], 'issue': 'source_critical_errors'})
    core_source_ids = set().union(*core_scopes(inventory, required_ufs, required_stages).values())
    em_artifacts = {}

    def artifact_fingerprint(path):
        info = path.stat()
        if not S_ISREG(info.st_mode):
            raise ValueError('Manifest PDF must be a regular file')
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    def probe_em_artifact(source):
        local, expected = source.get('local_path'), source.get('sha256')
        if not isinstance(local, str) or not _sha(expected):
            return None, None
        if workcopy_registry is not None:
            published = source_map.get(source.get('id'))
            if not published or published.get('sha256') != expected:
                return None, None
            try:
                artifact = workcopy_registry.verify_source(published)
                return artifact, expected
            except (OSError, RuntimeError, ValueError):
                return None, None
        try:
            artifact = manifest_pdf_path(root, source)
            fingerprint = artifact_fingerprint(artifact)
            cached = em_artifacts.get(artifact)
            if cached is not None and cached[0] == fingerprint:
                return artifact, cached[1]
            observed = _digest(artifact)
            if artifact_fingerprint(artifact) != fingerprint:
                return artifact, None
            em_artifacts[artifact] = fingerprint, observed
            return artifact, observed
        except (OSError, RuntimeError, ValueError):
            return None, None

    def em_pdf_for_evidence(source):
        published = source_map.get(source.get('id'))
        if not published or published.get('sha256') != source.get('sha256'):
            return None
        artifact, observed = probe_em_artifact(published)
        return artifact if observed == published.get('sha256') else None

    def source_for_pdf_proof(source):
        if profile != 'progressive-em':
            return source
        artifact = em_pdf_for_evidence(source)
        return dict(source, local_path=str(artifact.relative_to(root))) if artifact is not None else None

    def check_source_identities(source_ids):
        for source_id in sorted(source_ids):
            source, current = source_map.get(source_id), inventory_map[source_id]
            if (not source or source.get('uf') != current.get('uf') or
                    not _sha(source.get('sha256')) or source.get('sha256') != current.get('sha256')):
                identities.append({'source_id': source_id, 'issue': 'source_artifact_or_inventory_mismatch'})
                continue
            if any(source.get(field) != current.get(field) for field in ('stages', 'components', 'stage_component_inventory')):
                identities.append({'source_id': source_id, 'issue': 'source_scope_inventory_mismatch'})
            if source.get('critical_errors') or current.get('critical_errors'):
                identities.append({'source_id': source_id, 'issue': 'source_critical_errors'})
            if not _official_url(source.get('official_url')):
                proof_source = source_for_pdf_proof(source)
                if proof_source is None or not verify_official_url_attestation(proof_source, current, root):
                    identities.append({'source_id': source_id, 'issue': 'official_source_url_missing'})
            local = source.get('local_path')
            if profile == 'progressive-em':
                if local and probe_em_artifact(source)[1] != source['sha256']:
                    identities.append({'source_id': source_id, 'issue': 'primary_artifact_hash_mismatch'})
            elif local:
                artifact = (root / local).resolve()
                if not artifact.is_relative_to(root) or not artifact.is_file() or _digest(artifact) != source['sha256']:
                    identities.append({'source_id': source_id, 'issue': 'primary_artifact_hash_mismatch'})
    check_source_identities(core_source_ids)

    ids = {item.get('id') for item in bundle.get('items', [])}
    parents = {item.get('id'): item.get('parent_id') for item in bundle.get('items', []) if item.get('parent_id')}
    for child in parents:
        cursor, seen = child, set()
        while cursor in parents:
            if cursor in seen or parents[cursor] not in ids:
                identities.append({'item_id': child, 'issue': 'dangling_or_cyclic_parent'})
                break
            seen.add(cursor)
            cursor = parents[cursor]
    relation_ids = set()
    for relation in bundle.get('relations', []):
        members = relation.get('members', [])
        if (relation.get('id') in relation_ids or any(member.get('item_id') not in ids for member in members)
                or not {'source', 'target'}.issubset({member.get('role') for member in members})):
            identities.append({'relation_id': relation.get('id'), 'issue': 'invalid_relation'})
        relation_ids.add(relation.get('id'))
        if relation.get('pedagogical_review_status') == 'human_reviewed' and not any(
                event.get('actor_type') == 'human' and event.get('actor_id') for event in relation.get('review_events', [])):
            identities.append({'relation_id': relation.get('id'), 'issue': 'unsubstantiated_human_review'})

    with ExitStack() as stack:
        if workcopy_registry is not None:
            workcopy_registry.bind_cleanup(stack.callback)
        documents, page_texts, failed_documents = {}, {}, set()
        verified_source_workcopy = None
        workcopy_anchor_results = []

        def pdf_for_evidence(source):
            if profile == 'progressive-em':
                return em_pdf_for_evidence(source)
            local = source.get('local_path')
            if not local:
                return None
            artifact = (root / local).resolve()
            if artifact.is_relative_to(root) and artifact.is_file() and _digest(artifact) == source['sha256']:
                return artifact
            return None

        def literal_reviewer(item, source):
            """Reuse literal rules on current sampled pages, without an extraction job."""
            source_id = source['id']
            if source_id in failed_documents:
                return False
            try:
                if source_id not in documents:
                    import pymupdf
                    artifact = pdf_for_evidence(source)
                    if artifact is None:
                        return False
                    if workcopy_registry is not None:
                        documents[source_id] = workcopy_registry.document_for(source)
                    else:
                        documents[source_id] = stack.enter_context(pymupdf.open(artifact))
                document = documents[source_id]
                pages = []
                for evidence in item.get('evidence', []):
                    page_number = evidence.get('page')
                    if type(page_number) is not int or not 1 <= page_number <= len(document):
                        return False
                    page_key = (source_id, page_number)
                    if page_key not in page_texts:
                        # Share the same native-order text cache with census
                        # excerpt checks and the source's original extraction.
                        page_texts[page_key] = document[page_number - 1].get_text('text', sort=False)
                    pages.append({'page': page_number, 'text': page_texts[page_key]})
                from ingest import evidence_check
                if profile == 'progressive-em':
                    # The EM MVP proves source/page/code/text, not table geometry
                    # or local semester assignment. Preserve stored locators but
                    # do not require reconstructing their row/cell/bbox.
                    return _literal_evidence_decision(profile, item, source_id, pages)
                extracted = {'source_id': source_id, 'sha256': source['sha256'], 'pages': pages,
                             'source_text_decoding': source.get('glyph_replacements', []),
                             'source_native_text_order': source.get('native_text_order'),
                             'source_native_text_order_pages': source.get('native_text_order_pages')}
                evidence_check_passed = evidence_check(item, extracted, document)
                # Ingestion matching intentionally folds accents and hyphens;
                # a literal fallback must find the exact fragment on the page.
                body_excerpt_results = (
                    _legacy_body_excerpt_results(item, pages, document)
                    if evidence_check_passed else None)
                return _literal_evidence_decision(
                    profile, item, source_id, pages,
                    legacy_evidence_check_passed=evidence_check_passed,
                    legacy_body_excerpt_results=body_excerpt_results)
            except Exception:
                failed_documents.add(source_id)
                return False

        def census_evidence_reviewer(source, unit):
            nonlocal verified_source_workcopy
            if combined_workcopy_required and source.get('id') == 'rs-rcg-em':
                try:
                    if workcopy_ref is None:
                        workcopy_anchor_results.append(False)
                        return False
                    if verified_source_workcopy is None:
                        from progressive_em_canonical import _load_pinned_json_strict
                        parent_ref = combined_receipt_hint.get('parent', {})
                        _, parent_manifest = _load_pinned_json_strict(
                            root, parent_ref.get('path'), parent_ref.get('sha256'))
                        parent_sources = [row for row in parent_manifest.get('sources', [])
                                          if row.get('id') == 'rs-rcg-em']
                        if len(parent_sources) != 1:
                            raise ValueError('Combined receipt parent does not have unique RS source')
                        from progressive_em_workcopy import load_verified_workcopy, runtime_pin
                        if workcopy_registry is not None:
                            verified_source_workcopy = workcopy_registry.workcopy_for(parent_sources[0])
                        else:
                            verified_source_workcopy = load_verified_workcopy(root, workcopy_ref,
                                manifest_path=parent_ref['path'], manifest_sha256=parent_ref['sha256'],
                                source=parent_sources[0], expected_owner_uid=os.getuid(),
                                expected_runtime=runtime_pin(root))
                            stack.callback(verified_source_workcopy.close)
                    passed = verified_source_workcopy.anchor_matches(source, unit)
                    workcopy_anchor_results.append(passed)
                    return passed
                except Exception:
                    workcopy_anchor_results.append(False)
                    return False
            try:
                source_id = source['id']
                if source_id not in documents:
                    import pymupdf
                    artifact = pdf_for_evidence(source)
                    if artifact is None:
                        return False
                    if workcopy_registry is not None:
                        documents[source_id] = workcopy_registry.document_for(source)
                    else:
                        documents[source_id] = stack.enter_context(pymupdf.open(artifact))
                document = documents[source_id]
                page_number = unit['evidence_page']
                if not 1 <= page_number <= len(document):
                    return False
                page_key = (source_id, page_number)
                if page_key not in page_texts:
                    # Census excerpts are captured in the source's native text
                    # order. Geometric sorting can reorder multi-column/table
                    # headings and make exact anchored excerpts disappear.
                    page_texts[page_key] = document[page_number - 1].get_text('text', sort=False)
                normalize = lambda value: re.sub(r'\s*/\s*', '/', ' '.join(value.split())).casefold()
                return normalize(unit['excerpt']) in normalize(page_texts[page_key])
            except Exception:
                return False

        def dependency_target_reviewer(current, published):
            if profile == 'progressive-em':
                return current.get('uf') == published.get('uf') and em_pdf_for_evidence(current) is not None
            local = current.get('local_path')
            if not isinstance(local, str) or not local or current.get('uf') != published.get('uf'):
                return False
            try:
                artifact = (root / local).resolve()
                return (artifact.is_relative_to(root) and artifact.is_file()
                        and _sha(current.get('sha256')) and _digest(artifact) == current['sha256'])
            except (OSError, ValueError):
                return False

        def dependency_evidence_reviewer(owner, evidence):
            published = source_map.get(owner.get('id'))
            if not published or not dependency_target_reviewer(owner, published) or owner.get('sha256') != published.get('sha256'):
                return False
            if census_evidence_reviewer(owner, {'evidence_page': evidence['page'], 'excerpt': evidence['excerpt']}):
                return True
            if profile == 'progressive-em':
                artifact = em_pdf_for_evidence(owner)
                return artifact is not None and verify_reviewed_source_ocr(
                    root, owner, evidence, artifact_path=artifact,
                    artifact_bytes=(workcopy_registry.bytes_for(owner)
                                   if workcopy_registry is not None else None))
            return verify_reviewed_source_ocr(root, owner, evidence)

        def derived_ocr_reviewer(item, source, evidence):
            if profile == 'progressive-em':
                artifact = em_pdf_for_evidence(source)
                return artifact is not None and verify_derived_ocr(
                    root, item, source, evidence, artifact_path=artifact,
                    artifact_bytes=(workcopy_registry.bytes_for(source)
                                   if workcopy_registry is not None else None))
            return verify_derived_ocr(root, item, source, evidence)

        def pdf_proof_reviewer(reviewer):
            if profile != 'progressive-em':
                return reviewer

            def verify(item, source, sample):
                proof_source = source_for_pdf_proof(source)
                return proof_source is not None and reviewer(item, proof_source, sample)

            return verify

        # The RR scope interpretation was reviewed for exactly one immutable
        # artifact. Never bind it when artifact/schema verification failed or
        # when any proof is unavailable or differs from its fixed digest.
        alias_reviewers = []
        if artifact_verified:
            try:
                from rr_ei_scope_alias import compile_alias_reviewer
                proof_dir = root / 'docs/evidence/source-audit-rr/progressive-20261105'
                alias_reviewers.append(compile_alias_reviewer(
                    path.read_bytes(),
                    (proof_dir / 'rr-alias-eca-independent-review-20261105.json').read_bytes(),
                    (proof_dir / 'ei-census-and-samples-draft-v4.json').read_bytes()))
            except (OSError, ValueError, TypeError, KeyError):
                pass
            if profile == 'progressive-em':
                try:
                    from se_em_language_scope_alias import compile_manifest_alias_reviewer
                    reviewer = compile_manifest_alias_reviewer(root, path.read_bytes())
                    if reviewer is not None:
                        alias_reviewers.append(reviewer)
                except (OSError, ValueError, TypeError, KeyError):
                    pass
        alias_reviewer = None
        if alias_reviewers:
            def reviewed_scope_assignment(item, source):
                for reviewer in alias_reviewers:
                    assignment = reviewer(item, source)
                    if assignment:
                        return assignment
                return None
            alias_reviewer = reviewed_scope_assignment
        delivery_scope = None
        additions, exclusions = [], []
        if profile == 'progressive-em':
            from progressive_em_scope import inspect_delivery_scope
            delivery_scope = inspect_delivery_scope(root, delivery_scope_path, delivery_scope_sha256,
                inventory, bundle, _digest(path), core_scopes(inventory, required_ufs, required_stages),
                required_ufs, dependency_evidence_reviewer, probe_artifact=probe_em_artifact)
            if delivery_scope.get('source_partition_validated'):
                additions = delivery_scope['additional_fgb_sources']
                exclusions = delivery_scope['deferred_source_scopes']
                check_source_identities(set(additions) - core_source_ids)
                core_source_ids.update(additions)
            add('EM-SCOPE/ESC-02', delivery_scope['status'] == 'reviewed', delivery_scope,
                'Pinned independent FGB boundary review; mixed and unreviewed EM declarations retained')
        from se_em_sample_attestation import make_se_em_sample_reviewers
        from progressive_em_canonical import make_canonical_bncc_reviewer
        se_position_reviewer, se_transcription_reviewer, se_selected_for_coverage = \
            make_se_em_sample_reviewers(root, _digest(path), alias_reviewer) \
            if profile == 'progressive-em' else (None, None, None)
        if profile == 'progressive-em' and page_transcription_set_path is not None:
            from progressive_em_page_transcription import make_page_transcription_reviewer
            page_transcription_reviewer = make_page_transcription_reviewer(
                root, manifest_path=str(path.relative_to(root)), manifest_sha256=_digest(path),
                publication=bundle.get('id'), proof_path=page_transcription_set_path,
                proof_sha256=page_transcription_set_sha256, bundle=bundle,
                workcopy_registry=workcopy_registry)
        else:
            page_transcription_reviewer = None
        canonical_reviewer = make_canonical_bncc_reviewer(
            root, bundle, manifest_path=path,
            portability_receipt_path=canonical_portability_receipt_path,
            portability_receipt_sha256=canonical_portability_receipt_sha256,
            profile=profile, source_workcopy_ref=workcopy_ref,
            workcopy_registry=workcopy_registry) if profile == 'progressive-em' else None
        if canonical_reviewer is not None:
            native_census_reviewer = census_evidence_reviewer
            samples_by_page = collections.defaultdict(list)
            for sample in bundle.get('verification', {}).get('samples', []):
                samples_by_page[(sample.get('source_id'), sample.get('page'))].append(sample)
            sampled_ids = {sample.get('item_id') for group in samples_by_page.values() for sample in group}
            sampled_items = {item['id']: item for item in bundle.get('items', []) if item.get('id') in sampled_ids}

            def census_evidence_reviewer(source, unit):
                if native_census_reviewer(source, unit):
                    return True
                # A reviewed national occurrence can locate a code-only census
                # anchor in an image PDF. It does not prove the unit's count,
                # membership or completeness: validate_scope_census still does.
                published = source_map.get(source.get('id'))
                if not published or published.get('sha256') != source.get('sha256'):
                    return False
                for sample in samples_by_page.get((source['id'], unit.get('evidence_page')), []):
                    item = sampled_items.get(sample.get('item_id'))
                    if (item is not None and item.get('id') in unit.get('item_ids', [])
                            and isinstance(item.get('code'), str)
                            and str(unit.get('excerpt', '')).strip() == item['code']
                            and canonical_reviewer(item, published, sample)):
                        return True
                return False
        typography = make_typographic_reviewer(root, bundle, _digest(path), inventory)

        def literal_attestation(item, source, sample):
            return verify_literal_attestation(root, item, source, sample)

        report = inspect_progressive(bundle, inventory, required_ufs, literal_reviewer, census_evidence_reviewer,
                                     dependency_target_reviewer, dependency_evidence_reviewer,
                                     derived_ocr_reviewer, pdf_proof_reviewer(typography),
                                     pdf_proof_reviewer(literal_attestation),
                                     pdf_proof_reviewer(make_position_reviewer(root)), alias_reviewer, required_stages,
                                     exclusions, se_position_reviewer, se_transcription_reviewer,
                                     se_selected_for_coverage, additions, profile=profile,
                                     canonical_bncc_reviewer=canonical_reviewer,
                                     page_transcription_reviewer=page_transcription_reviewer)
        portability_validation = (canonical_reviewer.portability_validation
                                  if canonical_reviewer is not None else None)
    add('DAT-01/DAT-02/DAT-05', not identities, {'errors': identities}, 'bundle/current source inventory')
    add('BETA-01/ING-03', report['passed'], {'errors': report['errors'],
        'missing_scopes': [row for row in report['scope_readiness'] if not row['progressive_ready']],
        'samples': report['samples']}, 'source scope inventory and anchored literal samples')
    if canonical_portability_receipt_path is not None:
        validation = portability_validation if 'portability_validation' in locals() else None
        add('EM-CANONICAL-PORTABILITY', bool(validation and validation.get('valid')),
            validation or {'issues': ['Canonical portability receipt was not evaluated']},
            'Independently recomputed predecessor/successor manifests, sample plan, selector and historical reviews')
    pending = report['pending'] + [
        {'source_id': source_id, 'issue': 'whole_document_reconciliation_not_required_for_beta'}
        for source_id in sorted(core_source_ids)]
    pending += [{'source_id': source_id, 'issue': 'current_applicability_not_certified_by_beta'}
                for source_id in sorted(core_source_ids)]
    pending += [{'source_id': source.get('id'), 'issue': 'complementary_document_outside_functional_core'}
                for source in inventory if source.get('uf') in required_ufs and not _curricular_source(source)
                and source.get('id') not in core_source_ids]
    roles = collections.Counter(documentary_role(item) for item in bundle.get('items', []))
    result = {**report, 'passed': all(check['status'] == 'passed' for check in checks),
            'profile': profile, 'acceptance_level': 'progressive_em_beta' if profile == 'progressive-em' else 'progressive_beta',
            'integral_acceptance': False, 'publication': bundle.get('id'),
            'bundle_sha256': _digest(path), 'checks': checks, 'pending': pending,
            'granularity': {'learning_records': roles['learning'], 'context_records': roles['context'],
                            'context_blocks': len(context_groups(bundle.get('items', []))),
                            'decorative_records': roles['decorative'],
                            'policy': 'Source learning units; located context blocks; decorative details excluded from core.'},
            'criterion': 'Progressive nucleus requires an independently documented source census and anchored samples in EI/EF/EM of 27 UFs; census evidence requires documentary review and does not certify whole-document reconciliation or current applicability.'}
    if profile == 'progressive-em':
        if page_transcription_set_path is not None:
            detail = (page_transcription_reviewer.proof_set_report()
                      if callable(getattr(page_transcription_reviewer, 'proof_set_report', None)) else None)
            result['page_transcription_proof_set'] = detail or {
                'schema': 'curriculos/progressive-em-page-transcription-set/1',
                'path': page_transcription_set_path, 'sha256': page_transcription_set_sha256,
                'status': 'rejected_or_unavailable', 'rows': []}
        if workcopy_registry is not None:
            result['source_pdf_workcopy_set'] = {'schema': 'curriculos/progressive-em-source-workcopy-set/3',
                'path': source_workcopy_set_path, 'sha256': source_workcopy_set_sha256,
                'source_count': len(workcopy_registry.source_ids),
                'source_ids': list(workcopy_registry.source_ids),
                'fallback_disabled': True}
        if combined_workcopy_required:
            result['canonical_receipt_valid'] = bool(portability_validation and portability_validation.get('valid'))
            result['workcopy_anchor_verified'] = {
                'status': ('passed' if workcopy_anchor_results and all(workcopy_anchor_results)
                           else 'failed'),
                'proof_sha256': workcopy_ref['sha256'] if workcopy_ref else None,
                'anchor_results': workcopy_anchor_results,
                'meaning': 'RS census anchor callback only; does not imply census/readiness/acceptance'}
        result['delivery_scope'] = delivery_scope
        result['criterion'] = ('National FGB Ensino Medio acceptance requires all 27 UFs, a pinned independent FGB boundary review, '
            'and the declared EM scope inventory with independently reviewed FGB exclusions, retained mixed documents, '
            'census and anchored samples; EI/EF completion is deferred and cumulative structural integrity remains mandatory.')
        reviewed_ufs = set(delivery_scope.get('reviewed_ufs', []))
        result['fgb_ready_scopes'] = sum(row['progressive_ready'] and row['uf'] in reviewed_ufs
                                         for row in report['scope_readiness'])
        for row in result['coverage']:
            row.update(required_stages=['EM'], fgb_ready=row['progressive_ready'] and row['uf'] in reviewed_ufs)
        result['ufs_fgb_ready'] = sum(row['fgb_ready'] for row in result['coverage'])
        if delivery_scope['status'] != 'reviewed':
            result['pending'].append({'issue': 'fgb_scope_delimitation_not_accepted', 'details': delivery_scope['issues']})
    return result


def negative_self_test(required_stages=STAGES):
    """Small in-memory counterexample: other UFs cannot hide an absent scope."""
    sources, items, samples = [], [], []
    for uf in UFS:
        for stage in required_stages:
            source_id = f'fixture-{uf}-{stage}'
            sources.append({'id': source_id, 'uf': uf, 'stages': [stage], 'components': ['Core'],
                            'stage_component_inventory': {stage: ['Core']}, 'sha256': 'a' * 64})
            item = {'id': source_id, 'source_id': source_id, 'uf': uf, 'kind': 'habilidade',
                    'code': None, 'text': 'Real text fixture', 'positions': [{'stage': stage, 'component': 'Core'}],
                    'evidence': [{'source_id': source_id, 'page': 1, 'excerpt': 'Real text fixture'}]}
            items.append(item)
            sources[-1]['progressive_census'] = [{'stage': stage, 'component': 'Core',
                'artifact_sha256': 'a' * 64, 'method': 'isolated fixture', 'reviewer': 'test',
                'independent_of_extraction': True, 'units': [{'label': 'Core', 'page_start': 1,
                    'page_end': 1, 'stratum': 'Core', 'excerpt': 'fixture', 'evidence_page': 1,
                    'expected_learning_count': 1, 'item_ids': [source_id]}]}]
            samples.append({'item_id': item['id'], 'source_id': source_id, 'uf': uf, 'stage': stage,
                            'component': 'Core', 'code': None, 'page': 1, 'artifact_sha256': 'a' * 64,
                            'literal_text_in_page': True,
                            'text_sha256': hashlib.sha256(item['text'].encode()).hexdigest()})
    bundle = {'sources': sources, 'items': items, 'verification': {'samples': samples}}
    baseline = inspect_progressive(bundle, sources, literal_reviewer=lambda _item, _source: True,
                                   census_evidence_reviewer=lambda _source, _unit: True,
                                   position_reviewer=lambda _item, _source, _sample: True,
                                   required_stages=required_stages)
    mutated = {**bundle, 'items': items[1:], 'verification': {'samples': samples[1:]}}
    after = inspect_progressive(mutated, sources, literal_reviewer=lambda _item, _source: True,
                                census_evidence_reviewer=lambda _source, _unit: True,
                                position_reviewer=lambda _item, _source, _sample: True,
                                required_stages=required_stages)
    missing = [row for row in after['scope_readiness'] if not row['progressive_ready']]
    canonical = lambda value: json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
    return {'passed': baseline['passed'] and not after['passed'] and bool(missing),
            'profile': 'progressive-em' if tuple(required_stages) == ('EM',) else 'progressive', 'fixture_isolated': True, 'published_data_modified': False,
            **({'required_stages': ['EM'], 'deferred_stages': ['EI', 'EF']} if tuple(required_stages) == ('EM',) else {}),
            'baseline_passed': baseline['passed'], 'mutated_passed': after['passed'],
            'baseline_sha256': hashlib.sha256(canonical(bundle)).hexdigest(),
            'mutated_sha256': hashlib.sha256(canonical(mutated)).hexdigest(),
            'newly_missing_scope': missing,
            'assertions': {'missing_curricular_scope_blocks_beta': bool(missing) and not after['passed']}}
