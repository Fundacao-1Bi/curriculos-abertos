"""Review declared documentary dependencies without treating all as beta blockers.

This verifies classification of known dependencies, not that discovery is complete.
"""
from __future__ import annotations


def inspect_dependencies(inventory, bundle_sources, required_ufs, scopes, verify_target=None, verify_evidence=None,
                         required_stages=None, deferred=None):
    inventory_by_id = {s.get('id'): s for s in inventory}
    published_by_id = {s.get('id'): s for s in bundle_sources}
    issues = []
    for owner in inventory:
        if owner.get('uf') not in required_ufs:
            continue
        dependencies = owner.get('expected_related_documents', [])
        if not isinstance(dependencies, list):
            issues.append({'source_id': owner.get('id'), 'uf': owner.get('uf'), 'issue': 'dependency_inventory_invalid'})
            continue
        for index, dependency in enumerate(dependencies):
            label = {'source_id': owner.get('id'), 'uf': owner.get('uf'), 'dependency_index': index}
            if not isinstance(dependency, dict):
                issues.append({**label, 'issue': 'dependency_declaration_invalid'})
                continue
            review = dependency.get('progressive_core_review')
            if (not isinstance(review, dict) or type(review.get('essential')) is not bool
                    or any(not isinstance(review.get(k), str) or not review[k].strip()
                           for k in ('actor_id', 'method', 'rationale'))):
                issues.append({**label, 'issue': 'dependency_core_review_missing'})
                continue
            evidence = dependency.get('evidence')
            evidence = evidence if isinstance(evidence, list) else [evidence]
            anchored = [e for e in evidence if isinstance(e, dict)
                        and e.get('source_id') == owner.get('id')
                        and type(e.get('page')) is int and e['page'] > 0
                        and isinstance(e.get('excerpt'), str) and e['excerpt'].strip()]
            if not anchored:
                issues.append({**label, 'issue': 'dependency_review_evidence_missing'})
                continue
            if not review['essential']:
                if verify_evidence is None or not any(verify_evidence(owner, e) for e in anchored):
                    issues.append({**label, 'issue': 'dependency_review_evidence_unverified'})
                continue
            affected = review.get('affected_scopes')
            if (not isinstance(affected, list) or not affected or any(
                    not isinstance(scope, dict) or
                    (owner.get('uf'), scope.get('stage'), scope.get('component')) not in scopes
                    for scope in affected)):
                issues.append({**label, 'issue': 'dependency_affected_scope_missing_or_invalid'})
                continue
            label = {**label, 'affected_scopes': [
                {'stage': scope['stage'], 'component': scope.get('component')} for scope in affected]}
            # Validate against the full documentary inventory before deciding
            # whether a reviewed dependency belongs to this delivery milestone.
            # Missing/ambiguous declarations above remain blocking: an EF owner
            # alone does not prove that its dependency cannot affect EM.
            if required_stages is not None and not any(scope['stage'] in required_stages for scope in affected):
                if verify_evidence is not None and any(verify_evidence(owner, e) for e in anchored):
                    if deferred is not None:
                        deferred.append({**label, 'issue': 'dependency_outside_delivery_stages',
                                         'related_source_id': dependency.get('related_source_id')})
                    continue
                issues.append({**label, 'issue': 'dependency_review_evidence_unverified'})
                continue
            target_id, pin = dependency.get('related_source_id'), dependency.get('artifact_sha256')
            current, published = inventory_by_id.get(target_id), published_by_id.get(target_id)
            if (not current or not published or not isinstance(pin, str) or len(pin) != 64
                    or any(ch not in '0123456789abcdef' for ch in pin)
                    or current.get('sha256') != pin or published.get('sha256') != pin
                    or verify_target is None or not verify_target(current, published)):
                issues.append({**label, 'dependency_source_id': target_id,
                               'issue': 'essential_dependency_unavailable_or_unbound'})
            if verify_evidence is None or not any(verify_evidence(owner, e) for e in anchored):
                issues.append({**label, 'dependency_source_id': target_id,
                               'issue': 'essential_dependency_evidence_unverified'})
    return issues
