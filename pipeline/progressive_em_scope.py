"""Pinned documentary FGB boundary review over an unchanged cumulative corpus.

Version 1 retains every EM declaration. Version 2 may defer only independently
reviewed outside-FGB source/component declarations. Mixed documents remain
whole, unreviewed declarations remain mandatory, and no corpus data is changed.
"""
import hashlib
import json
import re
from datetime import date
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate delivery scope JSON key')
        result[key] = value
    return result


def inspect_delivery_scope(root, path, expected_sha256, inventory, bundle, bundle_sha256,
                           scopes, required_ufs, verify_evidence, *, probe_artifact=None):
    """Return a failed-closed report; a review is an input, never an approval flag."""
    result = {'status': 'pending', 'curriculum_part': 'formacao_geral_basica',
              'required_stages': ['EM'], 'deferred_stages': ['EI', 'EF'],
              'inventory_mode': 'conservative_full_em_envelope',
              'exclusions_applied': False, 'issues': [],
              'source_partition_validated': False, 'deferred_source_scopes': [],
              'additional_fgb_sources': [], 'reviewed_ufs': []}
    if path is None and expected_sha256 is None:
        result['issues'].append({'issue': 'fgb_scope_review_missing'})
        return result
    try:
        root = Path(root).resolve(strict=True)
        if path is None or not isinstance(expected_sha256, str) or not re.fullmatch(r'[a-f0-9]{64}', expected_sha256):
            raise ValueError('Delivery scope path and SHA-256 are required together')
        path = (root / path).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError('Delivery scope must be a file inside the project')
        result.update(path=str(path.relative_to(root)), sha256=expected_sha256)
        raw = path.read_bytes()
        if len(raw) > 16 * 1024 * 1024 or digest(raw) != expected_sha256:
            raise ValueError('Delivery scope size or hash mismatch')
        review = json.loads(raw, object_pairs_hook=unique_object,
                            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('Invalid number')))
        v2 = isinstance(review, dict) and review.get('schema') == 'curriculos/em-delivery-scope/2'
        allowed = {
                'schema', 'profile', 'curriculum_part', 'publication', 'bundle_sha256',
                'inventory_sha256', 'required_ufs', 'reviewer', 'method', 'reviewed_at',
                'independent_of_extraction', 'sources'}
        if v2 and 'additional_fgb_sources' in review:
            allowed.add('additional_fgb_sources')
        if (not isinstance(review, dict) or set(review) != allowed or
                review['schema'] not in ('curriculos/em-delivery-scope/1', 'curriculos/em-delivery-scope/2') or
                review['profile'] != 'progressive-em' or
                review['curriculum_part'] != result['curriculum_part']):
            raise ValueError('Invalid delivery scope contract')
        if (review['publication'] != bundle.get('id') or review['bundle_sha256'] != bundle_sha256 or
                review['inventory_sha256'] != digest(canonical(inventory))):
            raise ValueError('Delivery scope publication or inventory preimage mismatch')
        if (not isinstance(review['required_ufs'], list) or sorted(review['required_ufs']) != sorted(required_ufs)
                or any(not isinstance(review[k], str) or not review[k].strip()
                       for k in ('reviewer', 'method', 'reviewed_at'))
                or review['independent_of_extraction'] is not True):
            raise ValueError('Complete UF inventory and independent documentary reviewer required')
        if date.fromisoformat(review['reviewed_at']).isoformat() != review['reviewed_at']:
            raise ValueError('Delivery scope review date must be YYYY-MM-DD')
        published = {source['id']: source for source in bundle.get('sources', [])}
        current = {source['id']: source for source in inventory}
        additions = review.get('additional_fgb_sources', []) if v2 else []
        if (not isinstance(additions, list) or any(not isinstance(sid, str) for sid in additions)
                or len(set(additions)) != len(additions)):
            raise ValueError('Invalid additional FGB source inventory')
        for sid in additions:
            source, stored = current.get(sid), published.get(sid)
            if (not source or not stored or source.get('uf') not in required_ufs or
                    'EM' not in source.get('stages', []) or
                    (source.get('document_type') or source.get('doc_type')) != 'complemento_curricular' or
                    not source.get('mandatory', True) or not source.get('include_in_corpus', True) or
                    any(source.get(field) != stored.get(field) for field in
                        ('uf', 'stages', 'components', 'stage_component_inventory', 'delivery_role',
                         'document_type', 'doc_type', 'mandatory', 'include_in_corpus'))):
                raise ValueError('Additional FGB source must be a bound mandatory EM curricular supplement')
        if additions:
            # The same declaration algorithm is used for additions; record
            # presence and extraction success never determine their obligation.
            from progressive_delivery import core_scopes
            expanded = core_scopes(inventory, required_ufs, ('EM',), additions)
            scopes = {key: set(value) for key, value in scopes.items()}
            for key, source_ids in expanded.items():
                scopes.setdefault(key, set()).update(source_ids)
        expected = {}
        for (uf, stage, component), source_ids in scopes.items():
            if stage != 'EM':
                raise ValueError('Delivery scope expects the complete EM envelope')
            for source_id in source_ids:
                expected.setdefault(source_id, set()).add(component)
        if not isinstance(review['sources'], list):
            raise ValueError('Delivery scope sources required')
        seen, fgb_ufs, exclusions = set(), set(), []
        source_warnings = {}

        def probe_source_artifact(source):
            if probe_artifact is None:
                return None
            artifact_path, observed_sha256 = probe_artifact(source)
            expected_sha256 = source['sha256']
            if v2 and observed_sha256 != expected_sha256:
                sid = source['id']
                source_warnings[sid] = {
                    'issue': ('fgb_scope_source_artifact_hash_mismatch' if observed_sha256 else
                              'fgb_scope_source_artifact_unavailable'),
                    'severity': 'warning', 'source_id': sid, 'uf': source['uf'],
                    'manifest_path': source.get('local_path'),
                    'observed_path': str(artifact_path.relative_to(root)) if artifact_path else None,
                    'expected_sha256': expected_sha256, 'observed_sha256': observed_sha256,
                    'action': 'inspect_against_pinned_pdf_using_working_copies',
                }
            return artifact_path

        for entry in review['sources']:
            if not isinstance(entry, dict) or set(entry) != {'source_id', 'artifact_sha256', 'scopes'}:
                raise ValueError('Invalid delivery scope source')
            sid = entry['source_id']
            if not isinstance(sid, str) or sid in seen or sid not in expected or sid not in published:
                raise ValueError('Unknown, duplicate or non-EM delivery scope source')
            seen.add(sid)
            source = current[sid]
            if (not isinstance(entry['artifact_sha256'], str) or
                    not re.fullmatch(r'[a-f0-9]{64}', entry['artifact_sha256']) or
                    entry['artifact_sha256'] != source.get('sha256') or
                    entry['artifact_sha256'] != published[sid].get('sha256') or
                    source.get('uf') != published[sid].get('uf')):
                raise ValueError('Delivery scope source artifact mismatch')
            artifact_path = probe_source_artifact(published[sid])
            if not isinstance(entry['scopes'], list):
                raise ValueError('Delivery source scopes required')
            components = set()
            partitions = {}
            for scope in entry['scopes']:
                if (not isinstance(scope, dict) or set(scope) != {'component', 'part', 'rationale', 'evidence'} or
                        scope['part'] not in ('fgb', 'mixed', 'outside_fgb') or
                        not isinstance(scope['rationale'], str) or not scope['rationale'].strip()):
                    raise ValueError('Invalid FGB boundary classification')
                component = scope['component']
                if component is not None and not isinstance(component, str):
                    raise ValueError('Invalid delivery component')
                if component in components or component not in expected[sid]:
                    raise ValueError('Unknown or duplicate delivery component')
                components.add(component)
                partitions[component] = scope['part']
                if sid in additions and scope['part'] == 'outside_fgb':
                    raise ValueError('Additional FGB sources must retain every declared EM component')
                evidence = scope['evidence']
                if not isinstance(evidence, list) or not evidence:
                    raise ValueError('FGB boundary documentary evidence required')
                for anchor in evidence:
                    if (not isinstance(anchor, dict) or anchor.get('source_id') != sid or
                            type(anchor.get('page')) is not int or anchor['page'] < 1 or
                            not isinstance(anchor.get('excerpt'), str) or not anchor['excerpt'].strip()):
                        raise ValueError('FGB boundary documentary anchor invalid')
                    if sid in source_warnings:
                        continue
                    if 'visual_boundary_attestation' in anchor:
                        # An explicit failed image proof never falls back to a
                        # native substring or an unrelated OCR/census proof.
                        from fgb_visual_boundary import verify_visual_boundary_attestation
                        verified = verify_visual_boundary_attestation(
                            root, source, anchor, artifact_path=artifact_path)
                    else:
                        verified = verify_evidence is not None and verify_evidence(source, anchor)
                    if not verified:
                        if v2:
                            probe_source_artifact(published[sid])
                            if sid in source_warnings:
                                continue
                        raise ValueError('FGB boundary evidence not verified against the pinned source')
            if components != expected[sid]:
                raise ValueError('Delivery source scope inventory incomplete')
            if v2:
                import unicodedata
                normalized = {}
                for component, part in partitions.items():
                    key = (' '.join(unicodedata.normalize('NFC', component).split()).casefold()
                           if isinstance(component, str) else component)
                    if key in normalized and (part == 'outside_fgb') != (normalized[key] == 'outside_fgb'):
                        raise ValueError('Ambiguous normalized FGB component partition')
                    normalized[key] = part
            # Only verified source reviews can justify exclusions or count
            # towards a UF's review. Required additions stay in the denominator.
            if sid not in source_warnings:
                if any(part in ('fgb', 'mixed') for part in partitions.values()):
                    fgb_ufs.add(source['uf'])
                if v2:
                    exclusions.extend({'uf': source['uf'], 'stage': 'EM',
                                       'component': component, 'source_id': sid}
                                      for component, part in partitions.items() if part == 'outside_fgb')
        verified_sources = seen - source_warnings.keys()
        missing = sorted(set(expected) - verified_sources)
        if not v2 and missing:
            raise ValueError('Delivery scope source inventory incomplete')
        if not v2 and fgb_ufs != set(required_ufs):
            raise ValueError('FGB-bearing source required in every UF')
        if set(additions) - seen:
            raise ValueError('Additional FGB sources require complete independent reviews')
        reviewed_ufs = sorted(uf for uf in required_ufs if uf in fgb_ufs and
                              not any(current[sid]['uf'] == uf for sid in missing))
        result.update(status='reviewed' if not missing and fgb_ufs == set(required_ufs) else 'pending',
                      schema=review['schema'], reviewer=review['reviewer'], method=review['method'],
                      reviewed_at=review['reviewed_at'], inventory_sha256=review['inventory_sha256'],
                      reviewed_sources=len(verified_sources),
                      reviewed_scopes=sum(len(expected[sid]) for sid in verified_sources),
                      required_sources=len(expected), missing_source_ids=missing, reviewed_ufs=reviewed_ufs)
        if v2:
            result.update(inventory_mode='reviewed_source_scope_partition_mixed_retained',
                          source_partition_validated=True, exclusions_applied=bool(exclusions),
                          deferred_source_scopes=sorted(exclusions, key=lambda row: (row['uf'], row['source_id'], str(row['component']))),
                          additional_fgb_sources=sorted(additions),
                          unverified_additional_fgb_sources=sorted(set(additions) - verified_sources))
            result['issues'].extend(source_warnings[sid] for sid in sorted(source_warnings))
            if missing:
                result['issues'].append({'issue': 'fgb_scope_source_reviews_missing', 'source_ids': missing})
            missing_ufs = sorted(set(required_ufs) - set(reviewed_ufs))
            if missing_ufs:
                result['issues'].append({'issue': 'fgb_scope_uf_review_incomplete', 'ufs': missing_ufs})
    except (OSError, ValueError, TypeError, KeyError) as error:
        result['status'] = 'invalid'
        result['issues'].append({'issue': 'fgb_scope_review_invalid', 'details': str(error)})
    return result
