#!/usr/bin/env python3
"""Verify the pinned EM long-run entry without changing data or granting acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
UFS = set('AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO'.split())


def read_pin(root, ref):
    if not isinstance(ref, dict) or not isinstance(ref.get('path'), str):
        raise ValueError('Invalid pin')
    path = (root / ref['path']).resolve(strict=True)
    if not path.is_relative_to(root.resolve()) or not path.is_file():
        raise ValueError('Pin must be a file inside the workspace')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ref.get('sha256'):
        raise ValueError('Pin changed: ' + ref['path'])
    return raw



def source_tree_hash(root):
    paths = []
    for base in ('src', 'scripts', 'pipeline', 'tests', 'data/schema', 'data/manifests'):
        directory = root / base
        if directory.is_dir():
            paths.extend(p for p in directory.rglob('*') if p.is_file() and not p.name.endswith('.pyc')
                         and not any(part.startswith('.') or part == '__pycache__' for part in p.relative_to(directory).parts))
    for name in ('package.json', 'package-lock.json', 'tsconfig.json', 'next.config.ts', 'Dockerfile', 'compose.yaml', 'Makefile',
                 '.env.example', '.dockerignore', 'eslint.config.mjs', 'playwright.config.ts',
                 'docs/requirements.md', 'docs/delivery-policy.md', 'docs/em-delivery.md'):
        if (root / name).is_file():
            paths.append(root / name)
    value = hashlib.sha256()
    for path in sorted(paths):
        value.update(str(path.relative_to(root)).encode())
        value.update(b'\0')
        value.update(path.read_bytes())
        value.update(b'\0')
    return value.hexdigest()


def verify(root, checkpoint, verify_artifacts=False):
    cp = json.loads(checkpoint.read_bytes())
    if cp.get('schema') == 'curriculos/em-long-run-entry/2':
        return verify_reconciled_entry(root, cp, verify_artifacts)
    if cp.get('schema') != 'curriculos/em-long-run-entry/1':
        raise ValueError('Unsupported checkpoint')
    if cp.get('profile') != 'progressive-em' or set(cp.get('required_ufs', [])) != UFS or len(cp['required_ufs']) != 27:
        raise ValueError('The entry must retain all 27 UFs in progressive-em')
    if cp.get('national_acceptance') is not False or cp.get('default_promoted') is not False:
        raise ValueError('Preparation cannot grant acceptance or promotion')
    if cp.get('source_tree_sha256') != source_tree_hash(root):
        raise ValueError('Workspace code or source manifests changed; reconcile before continuation')
    refs = cp['inputs']
    for key in ('candidate', 'baseline', 'delivery_scope', 'inventory_overlay', 'preservation', 'route_proof', 'historical_gate'):
        if key not in refs:
            raise ValueError('Missing mandatory pin: ' + key)
    documents = {key: json.loads(read_pin(root, ref)) for key, ref in refs.items()}
    code = cp.get('code_pins', [])
    if not code or len({r['path'] for r in code}) != len(code):
        raise ValueError('Exact code pins required')
    for ref in code + cp.get('preserved_pins', []):
        read_pin(root, ref)
    bundle, gate, scope = (documents[k] for k in ('candidate', 'baseline', 'delivery_scope'))
    if gate.get('profile') != 'progressive-em' or gate.get('publication') != bundle.get('id') or gate.get('bundle_sha256') != refs['candidate']['sha256']:
        raise ValueError('Baseline must evaluate the exact candidate/profile')
    if scope.get('schema') != 'curriculos/em-delivery-scope/2' or scope.get('publication') != bundle['id'] or scope.get('bundle_sha256') != refs['candidate']['sha256']:
        raise ValueError('Documentary scope must bind the exact candidate')
    binding = gate.get('inventory_overlay', {})
    if binding.get('sha256') != refs['inventory_overlay']['sha256'] or binding.get('path') != refs['inventory_overlay']['path']:
        raise ValueError('Baseline overlay binding differs')
    ds = gate.get('delivery_scope', {})
    if ds.get('sha256') != refs['delivery_scope']['sha256'] or ds.get('path') != refs['delivery_scope']['path']:
        raise ValueError('Baseline documentary scope binding differs')
    if ds.get('source_partition_validated') is not True or ds.get('inventory_mode') != 'reviewed_source_scope_partition_mixed_retained':
        raise ValueError('Baseline must exercise the reviewed FGB source partition')
    rows = gate.get('scope_readiness', [])
    keys = [(r['uf'], r['stage'], r.get('component')) for r in rows]
    if len(set(keys)) != len(keys) or len(rows) != gate.get('required_scopes') or {r['uf'] for r in rows} != UFS or any(r['stage'] != 'EM' for r in rows):
        raise ValueError('Incomplete or duplicate EM denominator')
    if sum(r.get('progressive_ready') is True for r in rows) != gate.get('progressive_ready_scopes'):
        raise ValueError('Baseline counters differ from scope rows')
    if (gate.get('required_stages') != ['EM'] or gate.get('deferred_stages') != ['EI', 'EF']
            or gate.get('integral_acceptance') is not False or ds.get('status') not in ('pending', 'reviewed')):
        raise ValueError('Unexpected acceptance stages or documentary status')
    for key in ('required_scopes', 'progressive_ready_scopes', 'ufs_required', 'ufs_progressive_ready', 'ufs_fgb_ready', 'fgb_ready_scopes'):
        if type(gate.get(key)) is not int or gate[key] < 0:
            raise ValueError('Invalid integer counter: ' + key)
    reviewed = ds.get('reviewed_ufs')
    if not isinstance(reviewed, list) or len(set(reviewed)) != len(reviewed) or not set(reviewed).issubset(UFS):
        raise ValueError('Invalid reviewed UF inventory')
    if ds['status'] == 'reviewed' and (set(reviewed) != UFS or ds.get('issues') != []):
        raise ValueError('A complete documentary review must cover every UF')
    coverage = gate.get('coverage', [])
    if len(coverage) != 27 or {r.get('uf') for r in coverage} != UFS or gate['ufs_required'] != 27:
        raise ValueError('The coverage must contain exactly 27 unique UFs')
    for row in rows:
        if type(row.get('progressive_ready')) is not bool:
            raise ValueError('Scope readiness must be Boolean')
    for row in coverage:
        ready = all(r['progressive_ready'] for r in rows if r['uf'] == row['uf'])
        if (row.get('progressive_ready') is not ready or row.get('fgb_ready') is not (ready and row['uf'] in reviewed)
                or row.get('integral_acceptance') is not False):
            raise ValueError('UF readiness differs from the scope rows or boundary review')
    if (gate['ufs_progressive_ready'] != sum(r['progressive_ready'] for r in coverage)
            or gate['ufs_fgb_ready'] != sum(r['fgb_ready'] for r in coverage)
            or gate['fgb_ready_scopes'] != sum(r['progressive_ready'] and r['uf'] in reviewed for r in rows)):
        raise ValueError('UF or FGB counters differ from actual rows')
    checks = gate.get('checks', [])
    if len({c.get('id') for c in checks}) != len(checks):
        raise ValueError('Duplicate gate check IDs')
    for key in ('ING-04/OPS-02',):
        if len([c for c in checks if c.get('id') == key and c.get('status') == 'passed']) != 1:
            raise ValueError('Structural integrity must pass before continuation: ' + key)
    identity = next((c for c in checks if c.get('id') == 'DAT-01/DAT-02/DAT-05'), None)
    if identity is None or identity.get('details', {}).get('errors') != cp.get('known_identity_gaps'):
        raise ValueError('Identity gaps must be explicit and equal to the pinned baseline')
    structural = {'duplicate_source_id', 'duplicate_inventory_source_id', 'dangling_or_cyclic_parent', 'invalid_relation', 'unsubstantiated_human_review'}
    if any(e.get('issue') in structural for e in cp['known_identity_gaps']):
        raise ValueError('Structural defects prevent continuation')
    proof = documents['route_proof']
    if proof.get('status') != 'verified_private_source_update' or proof.get('new_acceptance_granted') is not False:
        raise ValueError('The real source-update route has not been verified')
    if proof.get('candidate_sha256') != refs['candidate']['sha256']:
        raise ValueError('Route proof and current candidate differ')
    if not isinstance(proof.get('evidence'), list) or not proof['evidence']:
        raise ValueError('Executed route evidence is required')
    for ref in proof['evidence']:
        read_pin(root, ref)
    qa = json.loads(read_pin(root, proof['qa_record']))
    receipt = json.loads(read_pin(root, proof['receipt']))
    if qa.get('status') != 'passed' or qa.get('kind') != 'se-source-receipt':
        raise ValueError('The guarded source receipt must have completed successfully')
    if receipt.get('publication_kind') != 'source_update_receipt' or receipt.get('target_source_ids') != ['se-curriculo-em'] or receipt.get('national_release_ready') is not False:
        raise ValueError('Unexpected receipt scope or acceptance claim')
    receipt_path = str((root / proof['receipt']['path']).resolve())
    matches = [row for row in qa.get('resources', []) if row.get('kind') == 'receipt-intent-output'
               and row.get('path') == receipt_path and row.get('status') == 'retained'
               and row.get('metadata', {}).get('observed_sha256') == proof['receipt']['sha256']
               and row.get('metadata', {}).get('observed_exists') is True
               and row.get('metadata', {}).get('observed_type') == 'file']
    if len(matches) != 1:
        raise ValueError('Receipt must be bound to the exact completed QA run')
    preservation = documents['preservation']
    if preservation.get('outside_target_bytes_equal') is not True or preservation.get('candidate_manifest_sha256') != refs['candidate']['sha256']:
        raise ValueError('Missing preservation proof for the candidate')
    artifact_count = 0
    if verify_artifacts:
        artifacts = [(part['path'], part['sha256']) for part in bundle.get('parts', [])]
        sources = {source['id']: source for source in bundle['sources']}
        for review in scope['sources']:
            source = sources[review['source_id']]
            artifacts.append((source['local_path'], review['artifact_sha256']))
        unique_artifacts = {}
        for relative, expected in artifacts:
            if relative in unique_artifacts and unique_artifacts[relative] != expected:
                raise ValueError('Conflicting artifact pins: ' + relative)
            unique_artifacts[relative] = expected
        for relative, expected in unique_artifacts.items():
            path = (root / relative).resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Artifact outside workspace or missing: ' + relative)
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError('Artifact changed: ' + relative)
            artifact_count += 1
    return {'entry_verified': True, 'ready_for_consolidation_work': True, 'publication': bundle['id'],
            'artifacts_verified': artifact_count, 'profile': 'progressive-em', 'required_ufs': 27, 'technical_ready_scopes': gate['progressive_ready_scopes'],
            'required_scopes': gate['required_scopes'], 'boundary_status': ds['status'],
            'external_documentary_gaps': cp.get('external_documentary_gaps', []),
            'national_acceptance': False, 'default_promoted': False,
            'limitations': ['A verified entry permits consolidation work; data acceptance and product journeys remain separate.',
                            'Resource inventory, QA executor admission and capacity must be checked again before each heavy operation.']}


def verify_reconciled_entry(root, cp, verify_artifacts=False):
    """Verify an operational reconciliation while keeping the /1 entry immutable.

    This is an admission to metadata/read-only review only. It deliberately does
    not assert that the successor has a fresh current-code gate or authorize
    consolidation work.
    """
    if cp.get('profile') != 'progressive-em' or set(cp.get('required_ufs', [])) != UFS or len(cp['required_ufs']) != 27:
        raise ValueError('The entry must retain all 27 UFs in progressive-em')
    if cp.get('national_acceptance') is not False or cp.get('default_promoted') is not False:
        raise ValueError('Preparation cannot grant acceptance or promotion')
    if cp.get('source_tree_sha256') != source_tree_hash(root):
        raise ValueError('Workspace code or source manifests changed; reconcile before continuation')
    hist_ref = cp.get('historical_entry')
    if (hist_ref.get('path') != 'docs/evidence/em-delivery-20261116/long-run-entry.json'
            or hist_ref.get('sha256') != '66be7d80412af4258d66609ac9964523b269163272b5fe532904fa0382a78877'):
        raise ValueError('Reconciliation must preserve the exact historical /1 checkpoint')
    historical = json.loads(read_pin(root, hist_ref))
    if historical.get('schema') != 'curriculos/em-long-run-entry/1':
        raise ValueError('Reconciliation must pin the immutable /1 entry')
    if historical.get('national_acceptance') is not False or historical.get('default_promoted') is not False:
        raise ValueError('Historical entry contains an acceptance or promotion claim')
    # Every historical input and preserved pin remains independently checked;
    # the obsolete aggregate source-tree hash is not reinterpreted as current.
    for ref in historical.get('inputs', {}).values():
        read_pin(root, ref)
    for ref in historical.get('preserved_pins', []):
        read_pin(root, ref)

    refs = cp.get('inputs')
    required = ('candidate', 'predecessor', 'preservation', 'delivery_scope',
                'inventory_overlay', 'historical_gate', 'successor_diagnostic',
                'lineage_reconciliation')
    if not isinstance(refs, dict) or any(key not in refs for key in required):
        raise ValueError('Missing mandatory reconciliation pin')
    documents = {key: json.loads(read_pin(root, refs[key])) for key in required}
    code = cp.get('code_pins', [])
    if not code or len({r.get('path') for r in code}) != len(code):
        raise ValueError('Exact current code pins required')
    for ref in code:
        read_pin(root, ref)
    candidate, predecessor, preservation, scope, diagnostic = (
        documents[k] for k in ('candidate', 'predecessor', 'preservation', 'delivery_scope', 'successor_diagnostic'))
    historical_candidate_ref = historical['inputs']['candidate']
    old_candidate = json.loads(read_pin(root, historical_candidate_ref))
    if (predecessor.get('id') != old_candidate.get('id')
            or refs['predecessor'].get('sha256') != historical_candidate_ref.get('sha256')):
        raise ValueError('Predecessor must be the exact historical candidate')
    if candidate.get('id') != 'ca-b9550082c1d748039110' or refs['candidate'].get('sha256') != '9b59ceb5a26733cd1dadaed8cfc874ea49a873a5e3d3f4120aee96773825dc5f':
        raise ValueError('Unexpected reconciled successor identity')
    if candidate.get('parent_publication') != predecessor.get('id'):
        raise ValueError('Successor manifest does not name the pinned predecessor')
    if preservation.get('candidate_manifest_sha256') != refs['candidate']['sha256'] or preservation.get('base_manifest_sha256') != refs['predecessor']['sha256'] or preservation.get('outside_target_bytes_equal') is not True:
        raise ValueError('Successor preservation proof does not bind the exact manifests')
    if scope.get('schema') != 'curriculos/em-delivery-scope/2' or scope.get('publication') != candidate['id'] or scope.get('bundle_sha256') != refs['candidate']['sha256']:
        raise ValueError('Documentary scope must bind the exact successor')
    if diagnostic.get('profile') != 'progressive-em' or diagnostic.get('publication') != candidate['id'] or diagnostic.get('bundle_sha256') != refs['candidate']['sha256']:
        raise ValueError('Historical successor diagnostic must bind the exact candidate/profile')
    ds = diagnostic.get('delivery_scope', {})
    if ds.get('path') != refs['delivery_scope']['path'] or ds.get('sha256') != refs['delivery_scope']['sha256'] or ds.get('status') != 'pending':
        raise ValueError('Successor diagnostic must bind a pending documentary scope')
    overlay = diagnostic.get('inventory_overlay', {})
    if overlay.get('path') != refs['inventory_overlay']['path'] or overlay.get('sha256') != refs['inventory_overlay']['sha256']:
        raise ValueError('Successor diagnostic overlay binding differs')
    if diagnostic.get('required_scopes') != 129 or diagnostic.get('ufs_required') != 27 or diagnostic.get('required_stages') != ['EM'] or diagnostic.get('integral_acceptance') is not False:
        raise ValueError('Successor diagnostic changed the national denominator or acceptance boundary')
    if diagnostic.get('passed') is not False:
        raise ValueError('A reconciled entry cannot assert a passed successor gate')
    lineage = documents['lineage_reconciliation']
    successor_lineage = lineage.get('candidate_lineage', {}).get('current_private_successor', {})
    if (lineage.get('schema') != 'curriculos/em-long-run-entry-reconciliation/2'
            or lineage.get('historical_entry', {}).get('path') != hist_ref.get('path')
            or lineage.get('historical_entry', {}).get('sha256') != hist_ref.get('sha256')
            or successor_lineage.get('publication') != candidate['id']
            or successor_lineage.get('sha256') != refs['candidate']['sha256']):
        raise ValueError('Lineage reconciliation does not bind the historical entry and successor')
    if cp.get('baseline_policy_current') is not False:
        raise ValueError('Reconciliation must state that the current-code baseline is pending')
    artifact_count = 0
    artifact_issues = []
    if verify_artifacts:
        sys.path.insert(0, str(ROOT / 'pipeline'))
        try:
            from source_pdf_workspace import manifest_pdf_path
        finally:
            sys.path.pop(0)
        artifacts = [(part['path'], part['sha256']) for part in candidate.get('parts', [])]
        sources = {source['id']: source for source in candidate.get('sources', [])}
        pdf_sources = {}
        for source in scope.get('sources', []):
            item = sources[source['source_id']]
            artifacts.append((item['local_path'], source['artifact_sha256']))
            pdf_sources[item['local_path']] = item
        unique_artifacts = {}
        for relative, expected in artifacts:
            if relative in unique_artifacts and unique_artifacts[relative] != expected:
                raise ValueError('Conflicting artifact pins: ' + relative)
            unique_artifacts[relative] = expected
        for relative, expected in unique_artifacts.items():
            try:
                path = (manifest_pdf_path(root, pdf_sources[relative]) if relative in pdf_sources
                        else (root / relative).resolve(strict=True))
                if not path.is_relative_to(root.resolve()) or not path.is_file():
                    raise ValueError('Artifact outside workspace or missing')
                digest_state = hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                        digest_state.update(chunk)
                digest = digest_state.hexdigest()
                if digest != expected:
                    raise ValueError('Artifact hash differs')
                artifact_count += 1
            except (OSError, ValueError) as error:
                artifact_issues.append({'path': relative, 'expected_sha256': expected, 'issue': str(error)})
    artifacts_complete = verify_artifacts and not artifact_issues
    return {'entry_verified': not verify_artifacts or artifacts_complete,
            'verification_status': 'verified_reconciliation' if not verify_artifacts or artifacts_complete else 'artifact_verification_failed',
            'ready_for_consolidation_work': False,
            'metadata_only_reconciliation': True, 'publication': candidate['id'],
            'artifacts_verified': artifact_count, 'profile': 'progressive-em',
            'required_ufs': 27, 'required_scopes': 129,
            'artifact_verification_complete': artifacts_complete,
            'artifact_issues': artifact_issues,
            'baseline_policy_current': False, 'national_acceptance': False,
            'default_promoted': False,
            'limitations': ['This checkpoint permits metadata initialization and read-only reconciliation only.',
                            'A fresh current-code gate and operation-specific admission are required before consolidation work.',
                            'Historical /1 code pins remain immutable historical evidence and are not compared with the current tree; current code is checked through /2 pins.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--checkpoint', required=True)
    parser.add_argument('--verify-artifacts', action='store_true', help='Also hash every shared shard and reviewed primary PDF')
    args = parser.parse_args()
    try:
        path = (ROOT / args.checkpoint).resolve(strict=True)
        if not path.is_relative_to(ROOT):
            raise ValueError('Checkpoint must be inside the workspace')
        result = verify(ROOT, path, args.verify_artifacts)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get('entry_verified') is True else 1
    except (OSError, ValueError, TypeError, KeyError) as error:
        print(json.dumps({'entry_verified': False, 'error': str(error)}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
