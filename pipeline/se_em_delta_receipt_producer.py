"""Materialize the pinned, peer-reviewed EM delta as a private source receipt.

This module has no real-data CLI. The QA watchdog worker is the only caller
that may pass an admitted ReceiptClaim to write_payload().
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
from pathlib import Path

import distribution
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from validate_artifact import validate_artifact

HISTORICAL_BASE_PATH = 'data/bundles/se-em-beta-two-scope-20261107-r1/snapshot.manifest.json'
HISTORICAL_BASE_SHA = '2067c5262d8598ef5fc95defbf072b80f5b3501403fd0ea3fffe7d41f46e8400'
HISTORICAL_BASE_ID = 'ca-072b72d738a73f0c9603'
BASE_PATH = 'data/bundles/fgb-source-binding-20261116-r1/snapshot.manifest.json'
BASE_SHA = 'a8cf069baa289ac077d7fd5542ee22d189997ec96d7de152b883c59d60ba9147'
BASE_ID = 'ca-455a4b3925bcfb29edb3'
PACKAGE_PATH = 'var/jobs/luna-se-20261109T185210Z-r4/reviews/se-em-source-delta-accumulator-partial-v9-mat-selector-completed-detached.json'
PACKAGE_SHA = '992938d51953be1157f031c7904f18b50a0a2611a31c367261abc043f8f4af84'
REVIEW_PATH = 'var/jobs/luna-se-20261109T185210Z-r4/reviews/se-em-source-delta-accumulator-partial-v9-mat-selector-completed-detached-independent-review-v1.json'
REVIEW_SHA = 'a2a48845284ed8e75070e4ce90e70ccbc1afe7be246e93e9f9a24712a18cc9c1'
TARGET = 'se-curriculo-em'
BR_CONTEXT = ('br-bncc-2018', 'br-bncc-computacao-2022', 'br-dcn-em-2024',
              'br-educacao-digital-midiatica-2025', 'br-ifa-parametros-2025',
              'br-referenciais-if-2019')
PENDING = 'Atualização delimitada; reconciliação documental e cobertura do alvo precisam ser revalidadas.'
ALLOWED_FIELDS = {'text', 'evidence', 'positions'}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _pinned_file(root: Path, relative: str, expected: str) -> bytes:
    original = root / relative
    try:
        components = original.relative_to(root).parts
    except ValueError as exc:
        raise ValueError(f'Pinned input escapes workspace: {relative}') from exc
    cursor = root
    for component in components:
        cursor = cursor / component
        if cursor.is_symlink():
            raise ValueError(f'Pinned input path contains a symlink: {relative}')
    path = original.resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f'Pinned input is not a regular workspace file: {relative}')
    data = path.read_bytes()
    if _sha(data) != expected:
        raise ValueError(f'Pinned input changed: {relative}')
    return data


def _verify_recursive_pins(root: Path, value, seen=None):
    seen = {} if seen is None else seen
    if isinstance(value, list):
        for row in value:
            _verify_recursive_pins(root, row, seen)
    elif isinstance(value, dict):
        if isinstance(value.get('path'), str) and isinstance(value.get('sha256'), str):
            path, digest = value['path'], value['sha256']
            if path in seen and seen[path] != digest:
                raise ValueError(f'Conflicting SHA-256 pins for {path}')
            if path not in seen:
                _pinned_file(root, path, digest)
                seen[path] = digest
        for row in value.values():
            _verify_recursive_pins(root, row, seen)
    return seen


def _field_sha_matches(value, expected) -> bool:
    # Older detached drafts used raw UTF-8 hashes for strings; the later
    # accumulator normalizes the same field hash to canonical JSON. Exact
    # before/after values and the full item preimage remain independently bound.
    candidates = {_sha(distribution.canonical(value))}
    if isinstance(value, str):
        candidates.add(_sha(value.encode('utf-8')))
    return expected in candidates


def verify_portability(historical, base, package):
    """Allow this exact metadata-only successor, never infer from a parent ID."""
    if historical.get('id') != HISTORICAL_BASE_ID or base.get('id') != BASE_ID:
        raise ValueError('Historical/current publication identity mismatch')
    pin = package.get('base', {}).get('manifest', {})
    if (pin.get('path') != HISTORICAL_BASE_PATH or pin.get('sha256') != HISTORICAL_BASE_SHA
            or package.get('base', {}).get('publication') != HISTORICAL_BASE_ID):
        raise ValueError('Detached package historical base mismatch')
    for key in ('parts', 'item_count', 'relation_count', 'source_count',
                'schema_version', 'schema_path', 'schema_sha256', 'coverage',
                'verification', 'source_reconciliation'):
        if historical.get(key) != base.get(key):
            raise ValueError('Portability requires unchanged ' + key)
    identity_keys = {'algorithm', 'sha256', 'items_jsonl_sha256', 'relations_jsonl_sha256'}
    known_digests = ('072b72d738a73f0c9603ea9ed538e6b7839db590613ef254b88062cfd3d95d05',
                     '455a4b3925bcfb29edb3abd4dc301c4cbdf5e324b5968fc3b8876db7f67475dd')
    for manifest, expected_digest in zip((historical, base), known_digests):
        identity = manifest.get('content_identity', {})
        if (set(identity) != identity_keys or identity.get('sha256') != expected_digest
                or manifest['id'] != 'ca-' + identity['sha256'][:20]):
            raise ValueError('Publication global identity is not the exact pinned digest')
    for key in ('algorithm', 'items_jsonl_sha256', 'relations_jsonl_sha256'):
        if historical['content_identity'][key] != base['content_identity'][key]:
            raise ValueError('Portability requires unchanged content collection identity: ' + key)
    before, after = historical.get('sources'), base.get('sources')
    if not isinstance(before, list) or not isinstance(after, list) or len(before) != len(after):
        raise ValueError('Portability source inventory mismatch')
    acquisition = {'error', 'collected_at', 'sha256', 'pdf_pages', 'acquisition_provenance',
                   'local_path', 'bytes', 'attempts', 'status'}
    changed_sources = []
    for old, new in zip(before, after):
        if old.get('id') != new.get('id'):
            raise ValueError('Portability source order/identity mismatch')
        if old == new:
            continue
        if old['id'] != 'pb-pcem':
            raise ValueError('Unexpected source delta in portability proof: ' + old['id'])
        changed = {key for key in set(old) | set(new)
                   if key not in old or key not in new or old[key] != new[key]}
        if changed != acquisition:
            raise ValueError('PB successor differs outside the reviewed acquisition fields')
        changed_sources.append(old['id'])
    if changed_sources != ['pb-pcem']:
        raise ValueError('Expected exactly the PB acquisition binding delta')
    return {'method': 'exact-shared-shards-and-metadata-portability/1',
            'historical_publication': HISTORICAL_BASE_ID, 'historical_sha256': HISTORICAL_BASE_SHA,
            'current_publication': BASE_ID, 'current_sha256': BASE_SHA,
            'historical_global_identity_sha256': historical['content_identity']['sha256'],
            'current_global_identity_sha256': base['content_identity']['sha256'],
            'unchanged_collection_identities': {key: base['content_identity'][key] for key in ('algorithm', 'items_jsonl_sha256', 'relations_jsonl_sha256')},
            'unchanged_shard_descriptors': len(base['parts']),
            'unchanged_item_count': base['item_count'],
            'unchanged_relation_count': base['relation_count'],
            'only_source_metadata_delta': changed_sources,
            'historical_acceptance_transferred': False}


def _apply_patches(root, items, package, review):
    if (package.get('schema') != 'curriculos/se-em-source-delta-accumulator-partial/1'
            or package.get('status') != 'partial_source_deltas_accumulated_detached_not_receipt_or_scope_acceptance'
            or package.get('mutation_performed') is not False
            or package.get('patch_count') != 11 or len(package.get('patches', [])) != 11):
        raise ValueError('EM accumulator is not the exact detached v9 package')
    if (review.get('status') != 'pass_with_limits'
            or review.get('input') != {'path': PACKAGE_PATH, 'sha256': PACKAGE_SHA, 'bytes': 209901}
            or review.get('mutation_performed') is not False):
        raise ValueError('Independent v9 review does not bind the pinned package')
    pin_chain = review.get('pin_chain', {})
    required_pin_chain = ('v9_supersedes_exact_v8', 'all_existing_v8_inputs_preserved',
                          'new_postimage_author_visual_and_independent_review_pins_match',
                          'all_component_draft_review_and_input_pins_match')
    if any(pin_chain.get(name) is not True for name in required_pin_chain):
        raise ValueError('Independent v9 review pin chain is incomplete')
    checks = review.get('structural_checks', {})
    for name in ('v8_base_and_source_preserved', 'v8_first_nine_patch_objects_preserved_exactly',
                 'v8_prior_inputs_preserved', 'two_new_selector_ids_disjoint_from_prior_nine',
                 'candidate_shard_write', 'mutation_performed'):
        expected = False if name in ('candidate_shard_write', 'mutation_performed') else True
        if checks.get(name) is not expected:
            raise ValueError(f'Independent review structural check failed: {name}')
    if checks.get('patch_count_and_records') != 11 or checks.get('unique_patch_ids') != 11:
        raise ValueError('Independent review count check failed')
    if package.get('source') != {'id': TARGET, 'sha256': '91fb4796d01e14370b67d0ca11b7069438a4127ff9c13c068ed2a6f65c3cb69b'}:
        raise ValueError('Accumulator source pin mismatch')
    review_rows = package.get('component_drafts')
    if not isinstance(review_rows, list):
        raise ValueError('Component-level review inventory is missing')
    def expected_component(code):
        if code.startswith('EM13CHS'):
            return 'Ciências Humanas e Sociais Aplicadas'
        if code in ('EM13CNT101', 'EM13CNT310'):
            return 'Ciências da Natureza e suas Tecnologias'
        if code == 'EM13CNT309':
            return 'Ciências da Natureza e suas Tecnologias (EM13CNT309 position/evidence)'
        if code == 'EM13LGG604':
            return 'Linguagens e suas Tecnologias (EM)'
        if code in ('EM13MAT201', 'EM13MAT313', 'EM13MAT314'):
            return 'Matemática (three semester-position proposals)'
        if code in ('EM13MAT101', 'EM13MAT511'):
            return 'Matemática (two remaining selector postimages)'
        raise ValueError(f'Unexpected SE EM patch code: {code}')
    matched_counts = {row.get('component'): 0 for row in review_rows if isinstance(row, dict)}
    for patch in package.get('patches', []):
        component = expected_component(patch.get('code', ''))
        matches = [row for row in review_rows if row.get('component') == component]
        if len(matches) != 1:
            raise ValueError(f'Patch lacks one component review: {patch.get("code")}')
        row = matches[0]
        review_pin = row.get('independent_review')
        if not isinstance(review_pin, dict):
            raise ValueError(f'Patch lacks an independent review pin: {patch.get("code")}')
        peer = json.loads(_pinned_file(root, review_pin['path'], review_pin['sha256']))
        status = peer.get('status')
        if not isinstance(status, str) or not any(token in status for token in ('pass', 'admissible')):
            raise ValueError(f'Component peer review is not positive: {patch.get("code")}')
        matched_counts[component] += 1
    if any(matched_counts.get(row.get('component')) != row.get('patch_count') for row in review_rows):
        raise ValueError('Component review patch counts do not match package targets')
    by_id = {item['id']: copy.deepcopy(item) for item in items if item.get('source_id') == TARGET}
    if len(by_id) != sum(item.get('source_id') == TARGET for item in items):
        raise ValueError('Duplicate EM target item')
    changed = set()
    for patch in package['patches']:
        item_id = patch.get('item_id')
        item = by_id.get(item_id)
        if item is None or item_id in changed or item.get('code') != patch.get('code'):
            raise ValueError('Delta target identity/code mismatch')
        preimage = patch.get('preimage_sha256') or patch.get('preimage_item_sha256')
        if not isinstance(preimage, str) or _sha(distribution.canonical(item)) != preimage:
            raise ValueError(f'Exact canonical preimage mismatch: {item_id}')
        fields = patch.get('fields')
        declared = patch.get('changed_fields')
        if not isinstance(fields, dict) or set(fields) != set(declared or []) or not set(fields).issubset(ALLOWED_FIELDS):
            raise ValueError(f'Unsupported delta field set: {item_id}')
        updated = copy.deepcopy(item)
        for name, field in fields.items():
            if not isinstance(field, dict) or field.get('before') != item.get(name):
                raise ValueError(f'Exact field preimage mismatch: {item_id}/{name}')
            if ((field.get('before_sha256') is not None and not _field_sha_matches(field['before'], field['before_sha256']))
                    or (field.get('after_sha256') is not None and not _field_sha_matches(field['after'], field['after_sha256']))):
                raise ValueError(f'Field hash mismatch: {item_id}/{name}')
            updated[name] = copy.deepcopy(field['after'])
        postimage = patch.get('postimage_sha256')
        if postimage is not None and _sha(distribution.canonical(updated)) != postimage:
            raise ValueError(f'Exact canonical postimage mismatch: {item_id}')
        if patch.get('postimage') is not None and patch['postimage'] != updated:
            raise ValueError(f'Embedded full postimage mismatch: {item_id}')
        if postimage is None and patch.get('postimage') is None and not all(
                field.get('before_sha256') is not None and field.get('after_sha256') is not None
                for field in fields.values()):
            raise ValueError(f'Postimage lacks full-item or complete field hashes: {item_id}')
        if patch.get('preimage') is not None and patch.get('postimage') is not None:
            if patch['preimage'] != item:
                raise ValueError(f'Embedded full preimage mismatch: {item_id}')
        by_id[item_id].clear()
        by_id[item_id].update(updated)
        changed.add(item_id)
    if len(changed) != 11:
        raise ValueError('Expected all eleven reviewed EM deltas')
    for index, item in enumerate(items):
        if item['id'] in changed:
            items[index] = by_id[item['id']]
    return changed


def _pending_target_coverage(rows, selected):
    output = []
    target_rows = 0
    excluded_target_rows = 0
    for row in rows:
        for key in ('expected_parts', 'processed_parts', 'reconciled_parts', 'partial_parts'):
            parts = row.get(key) or []
            if not isinstance(parts, list):
                raise ValueError('Coverage dependency inventory is ambiguous')
            if any(isinstance(part, dict) and part.get('source_id') != TARGET
                   and part.get('related_source_id') == TARGET for part in parts):
                raise ValueError('Selected-source coverage depends on the target source')
        ids = row.get('source_ids')
        if not isinstance(ids, list) or not ids:
            continue
        ids_set = set(ids)
        if TARGET in ids_set and not ids_set.issubset(selected):
            # These grouped rows describe six SE sources. Do not widen the
            # receipt context beyond the reviewed target plus unchanged BR.
            excluded_target_rows += 1
            continue
        if ids_set.issubset(selected):
            item = copy.deepcopy(row)
            if TARGET in ids_set:
                target_rows += 1
                item.update(ready=False, reconciled=False,
                            editorial_completeness='pending_revalidation',
                            technical_verification='pending_revalidation',
                            mapping_coverage='pending_revalidation_after_source_update',
                            whole_source_reconciliation_complete=False)
                item['pending'] = list(dict.fromkeys([*(item.get('pending') or []), PENDING]))
                item['reconciled_parts'] = []
                item['reconciled_parts_count'] = 0
                item['partial_parts'] = []
                item['partial_parts_count'] = 0
                item['whole_sources_reconciled'] = [x for x in item.get('whole_sources_reconciled', []) if x != TARGET]
                item['whole_sources_pending'] = list(dict.fromkeys([*(item.get('whole_sources_pending') or []), TARGET]))
                issues = item.get('reconciliation_issues') or []
                if any(not isinstance(i, dict) or not isinstance(i.get('source_id'), str) for i in issues):
                    raise ValueError('Coverage reconciliation issues are not source-attributed')
                item['reconciliation_issues'] = [i for i in issues if i['source_id'] != TARGET] + [{
                    'source_id': TARGET, 'issues': ['reviewed_delta_requires_reconciliation'],
                    'unaccounted_item_count': 1355}]
            output.append(item)
    if not target_rows and not excluded_target_rows:
        raise ValueError('No target coverage row is present in the pinned base')
    return output, excluded_target_rows


def _load_scoped_context(root, base, selected_ids):
    items, relations, target_ids = [], [], set()
    for part in base['parts']:
        original = root / part['path']
        if (original.resolve(strict=True) != original or not original.is_relative_to(root / 'data/bundles')
                or original.is_symlink() or original.stat().st_size != part['bytes']
                or _file_sha(original) != part['sha256']):
            raise ValueError('Selected-context shard input changed')
        decoded, size, count = hashlib.sha256(), 0, 0
        with gzip.open(original, 'rb') as stream:
            while line := stream.readline(8 * 1024**2 + 1):
                if len(line) > 8 * 1024**2:
                    raise ValueError('Selected-context record exceeds bound')
                decoded.update(line); size += len(line); count += 1
                row = json.loads(line)
                if part['kind'] == 'items':
                    if row.get('source_id') in selected_ids:
                        items.append(row)
                        if row.get('source_id') == TARGET:
                            target_ids.add(row['id'])
                elif any(member.get('item_id') in target_ids for member in row.get('members', [])):
                    relations.append(row)
        if (decoded.hexdigest() != part['decoded_sha256'] or size != part['decoded_bytes']
                or count != part['records']):
            raise ValueError('Selected-context shard decoded identity changed')
    return items, relations


def prepare_payload(root, created_at):
    root = Path(root).resolve(strict=True)
    base_bytes = _pinned_file(root, BASE_PATH, BASE_SHA)
    package_bytes = _pinned_file(root, PACKAGE_PATH, PACKAGE_SHA)
    review_bytes = _pinned_file(root, REVIEW_PATH, REVIEW_SHA)
    base_path = root / BASE_PATH
    base = json.loads(base_bytes)
    historical = json.loads(_pinned_file(root, HISTORICAL_BASE_PATH, HISTORICAL_BASE_SHA))
    package = json.loads(package_bytes)
    review = json.loads(review_bytes)
    portability = verify_portability(historical, base, package)
    if base.get('id') != BASE_ID or base.get('publication_kind') != 'global_source_update_candidate':
        raise ValueError('Pinned progressive base identity mismatch')
    validate_artifact(root, base_path)
    referenced = _verify_recursive_pins(root, {'package': package, 'review': review})
    if not referenced:
        raise ValueError('Accumulator has no authenticated evidence inputs')
    if package.get('relation_boundary_v2', {}).get('status') != 'relation_boundary_verified_no_relation_shard_delta_for_four_items':
        raise ValueError('Pinned relation-boundary report status mismatch')
    if not isinstance(created_at, str) or not created_at.endswith('Z'):
        raise ValueError('QA run must supply a canonical UTC timestamp')
    selected_ids = {TARGET, *BR_CONTEXT}
    sources_by_id = {source['id']: source for source in base['sources']}
    if len(sources_by_id) != base['source_count'] or not selected_ids.issubset(sources_by_id):
        raise ValueError('Pinned target/context source inventory is incomplete')
    sources = [copy.deepcopy(sources_by_id[source_id]) for source_id in sorted(selected_ids)]
    target_source = sources_by_id[TARGET]
    if target_source.get('sha256') != package['source']['sha256']:
        raise ValueError('Target source artifact pin differs from accumulator')
    items, relations = _load_scoped_context(root, base, selected_ids)
    if not items or sum(item.get('source_id') == TARGET for item in items) != 1355:
        raise ValueError('Target source item census changed')
    changed_ids = _apply_patches(root, items, package, review)
    item_ids = {item['id'] for item in items}
    for relation in relations:
        if any(member.get('item_id') not in item_ids for member in relation['members']):
            raise ValueError('Target-touching relation references a source outside BR context')
    source_reconciliation = [copy.deepcopy(row) for row in base.get('source_reconciliation', [])
                             if row.get('source_id') in selected_ids]
    if len(source_reconciliation) != len(selected_ids) or {row.get('source_id') for row in source_reconciliation} != selected_ids:
        raise ValueError('Target/context reconciliation inventory mismatch')
    target_count = sum(item.get('source_id') == TARGET for item in items)
    for row in source_reconciliation:
        dependencies = row.get('required_related_documents') or []
        if row['source_id'] != TARGET and any(
                isinstance(dep, dict) and dep.get('related_source_id') == TARGET
                for dep in dependencies):
            raise ValueError('BR context reconciliation depends on target-source refresh')
        if row['source_id'] == TARGET:
            prior_sha = _sha(distribution.canonical(row))
            row.update(own_source_reconciled=False, whole_source_reconciled=False,
                       actual_item_count=target_count, accounted_item_count=0,
                       unaccounted_item_count=target_count, record_path=None,
                       record_sha256=None, reconciled_parts=[], partial_parts=[],
                       part_results=[], issues=['reviewed_delta_requires_reconciliation'],
                       previous_base_report_sha256=prior_sha)
    coverage, excluded_target_coverage_rows = _pending_target_coverage(base.get('coverage', []), selected_ids)
    schema_path = root / base['schema_path']
    fingerprint = guarded_producer_fingerprint(schema_path)
    metadata = {key: copy.deepcopy(base[key]) for key in
                ('schema_version', 'schema_path', 'schema_sha256', 'extraction_revision', 'mapping_revision', 'rights')}
    metadata.update(
        created_at=created_at, sources=sources, coverage=coverage,
        publication_kind='source_update_receipt', base_publication=BASE_ID,
        base_publication_sha256=BASE_SHA, base_artifact=BASE_PATH,
        base_artifact_sha256=BASE_SHA, context_publication=BASE_ID,
        target_source_ids=[TARGET], context_source_ids=list(BR_CONTEXT),
        national_release_ready=False,
        coverage_statement='Recibo de delta EM limitado; recortes e reconciliação integral continuam pendentes.',
        changelog=[{'type': 'reviewed_source_delta', 'source_id': TARGET,
                    'description': 'Onze postimages revisadas aplicadas às preimages exatas da base PB; portabilidade ca-072 conferida, sem novo aceite curricular.',
                    'accumulator_path': PACKAGE_PATH, 'accumulator_sha256': PACKAGE_SHA,
                    'independent_review_path': REVIEW_PATH, 'independent_review_sha256': REVIEW_SHA}],
        verification={'samples': [], 'verifier_type': 'automated',
                      'human_pedagogical_review': False,
                      'binding_scope': 'delta materialization only; documentary reconciliation, progressive census and acceptance remain pending'},
        source_reconciliation=source_reconciliation,
        guarded_receipt_producer=fingerprint,
        reviewed_delta_provenance={'method': 'se-em-reviewed-delta-receipt/1',
                                   'base_manifest_sha256': BASE_SHA,
                                   'portability': portability,
                                   'accumulator_sha256': PACKAGE_SHA,
                                   'independent_review_sha256': REVIEW_SHA,
                                   'authenticated_evidence_paths': sorted(referenced),
                                   'changed_item_ids': sorted(changed_ids),
                                   'excluded_grouped_target_coverage_rows': excluded_target_coverage_rows,
                                   'scope': 'target full-source items plus exact BR context; not editorial or UF readiness'})
    plan = plan_receipt_resources(metadata, items, relations)
    if plan['item_count'] != len(items) or plan['relation_count'] != len(relations):
        raise ValueError('Receipt plan dropped source or target-touching relation records')
    # Recheck all immutable inputs immediately before the caller acquires the
    # content-addressed claim; no output has been written at this point.
    _pinned_file(root, BASE_PATH, BASE_SHA)
    _pinned_file(root, PACKAGE_PATH, PACKAGE_SHA)
    _pinned_file(root, REVIEW_PATH, REVIEW_SHA)
    return {'metadata': metadata, 'items': items, 'relations': relations,
            'plan': plan, 'changed_item_ids': sorted(changed_ids),
            'target_item_count': target_count, 'context_source_ids': list(BR_CONTEXT),
            'portability': portability}


def write_payload(claim, payload):
    if not isinstance(payload, dict) or payload.get('plan') != claim.plan:
        raise ValueError('Claim does not match prepared SE EM receipt')
    if payload['metadata'].get('target_source_ids') != [TARGET]:
        raise ValueError('SE EM receipt target changed')
    return write_claimed_receipt(claim, payload['metadata'], payload['items'], payload['relations'])


if __name__ == '__main__':
    raise SystemExit('No standalone real-data CLI; use scripts/qa-se-em-receipt-run.ts')
