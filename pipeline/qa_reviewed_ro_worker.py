"""Admitted RO-EI receipt worker; no standalone national-data CLI.

The caller must bind the reviewed source request, materialize and register its
inputs, reserve capacity, and launch this worker under the parent watchdog.
"""
from __future__ import annotations
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from receipt_claim import ReceiptClaim, ClaimError, _read_private
from receipt_workspace import ReceiptWorkspace
from reviewed_to_runtime_identity import capture as runtime_identity
from validate_artifact import validate_artifact
from qa_reviewed_to_worker import _pipeline_hash, _sha
from mt_ei_authenticated_base import _read_verified

_PINS = {
 'base': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'adapter': ('data/manifests/uncoded/ro-ei-complete-primary.json','614d26c2a9ef233ad290d0b879a934954a7eaa9be0eca209c31177b539e9d8a7'),
 'patch': ('var/jobs/ro-ei-source-patch-20261105/source-patch-v2.json','6fa25bd35b261445a5588b2bb5f357d801853344badd8d480f507eaa8e66b8e1'),
 'collision': ('var/jobs/ro-ei-id-scan-20261105/report.json','db2a70d77632e48c7d02b25a1e941a00b6e1b9f573355cbaa71cfd4022b5d54e'),
 'review': ('docs/evidence/ro-ei-p74-p97-correction-20261105/page65-independent-review.json','b586c9e3e24e96ce1f8f04de201f1bca5f5535321d9306199270f61baff80368'),
 'proposal': ('docs/evidence/ro-ei-p74-p97-correction-20261105/ordered-source-proposal-v2.json','fb6279607de66a15701804b0a988ea67ccd57a729dd23aec327bddabd13676df'),
 'pdf': ('data/raw/RO/ro-rcro-ei.pdf','ab2d01a92bf251cd0f6177013a840543eb3ca837ede374f74b2c2d2f0abd355d'),
}

def _expected_inventory(base, pipeline_names):
    result={name:digest for name,digest in _PINS.values()}
    if len(result) != len(_PINS):
        raise ClaimError('duplicate authenticated control')
    def add(name,digest):
        if (not isinstance(name,str) or not name or '\\' in name or Path(name).is_absolute()
                or any(x in ('','.','..') for x in name.split('/'))
                or not isinstance(digest,str) or len(digest)!=64
                or any(c not in '0123456789abcdef' for c in digest)
                or (name in result and result[name]!=digest)):
            raise ClaimError('invalid authenticated inventory')
        result[name]=digest
    if base['schema_path'] in result:
        raise ClaimError('schema collides with authenticated control')
    add(base['schema_path'],base['schema_sha256'])
    parts=base['parts']
    if not isinstance(parts,list) or not parts: raise ClaimError('invalid authenticated part inventory')
    part_names=set()
    for part in parts:
        if not isinstance(part,dict) or not isinstance(part.get('path'),str) or part['path'] in part_names or part['path'] in result:
            raise ClaimError('duplicate or invalid authenticated part')
        part_names.add(part['path']); add(part['path'],part.get('sha256'))
    for name in pipeline_names:
        if (not isinstance(name,str) or not name.endswith('.py') or '/' in name
                or '\\' in name or name in ('.','..') or f'pipeline/{name}' in result):
            raise ClaimError('invalid authenticated pipeline inventory')
        result[f'pipeline/{name}']=None
    return result


def _authenticated_manifest(root, name, expected):
    """Parse only the bounded manifest bytes authenticated by the same read."""
    try:
        return json.loads(_read_verified(root, name, expected, None, 64 * 1024**2))
    except (OSError, ValueError, TypeError) as exc:
        raise ClaimError('RO authenticated inventory invalid') from exc


def _verify_inputs(root, parent, record):
    values=record.get('inputs', {})
    if record.get('kind') != 'reviewed-ro' or values.get('reviewed_ro_request')!='ro-ei-reviewed-v1' or values.get('receipt_child_workspace') is not True:
        raise ClaimError('RO reviewed request not admitted')
    budget=record.get('budget') or {}; reserve=budget.get('reserve_bytes'); required=budget.get('required_free_bytes')
    if type(reserve) is not int or type(required) is not int or reserve<20*1024**3 or required-reserve<4*1024**3:
        raise ClaimError('RO receipt capacity reservation missing')
    created=values.get('reviewed_ro_created_at')
    if not isinstance(created,str) or not created: raise ClaimError('RO creation time missing')
    base = None
    for key,(name,expected) in _PINS.items():
        path=root/name
        if values.get('reviewed_ro_'+key+'_path')!=name or values.get('reviewed_ro_'+key+'_sha256')!=expected:
            raise ClaimError('RO reviewed input differs')
        if key == 'base':
            base = _authenticated_manifest(root, name, expected)
        elif path.resolve(strict=True)!=path or not path.is_file() or _sha(path)!=expected:
            raise ClaimError('RO reviewed input differs')
    pipeline=root/'pipeline'
    if pipeline.resolve(strict=True)!=pipeline or _pipeline_hash(pipeline)!=values.get('reviewed_ro_pipeline_sha256'):
        raise ClaimError('RO reviewed pipeline changed')
    if not sys.path or Path(sys.path[0]).resolve(strict=True)!=pipeline:
        raise ClaimError('child pipeline must be first on import path')
    parent_pipeline=parent/'pipeline'
    if parent_pipeline.resolve(strict=True)!=parent_pipeline or not parent_pipeline.is_dir():
        raise ClaimError('parent pipeline unavailable')
    expected={p.name for p in parent_pipeline.glob('*.py')}
    if not expected or any(not (pipeline/name).is_file() or (pipeline/name).resolve(strict=True)!=pipeline/name for name in expected):
        raise ClaimError('child pipeline incomplete')
    try:
        inventory=_expected_inventory(base,expected)
    except (KeyError,TypeError,ValueError) as exc:
        raise ClaimError('RO authenticated inventory invalid') from exc
    runtime=runtime_identity(parent)
    if values.get('reviewed_ro_runtime_identity')!=json.dumps(runtime,sort_keys=True,ensure_ascii=False,separators=(',',':')):
        raise ClaimError('RO runtime differs from ledger')
    dependency_dirs={Path(runtime['purelib']),Path(runtime['platlib'])}
    for entry in sys.path[1:]:
        try: path=Path(entry or os.getcwd()).resolve(strict=True)
        except (OSError,ValueError): continue
        if path in dependency_dirs: continue
        if path==parent or (path.is_relative_to(parent) and not path.is_relative_to(root)):
            raise ClaimError('parent workspace is present in child import path')
    for path in pipeline.glob('*.py'):
        module=sys.modules.get(path.stem)
        if module is not None:
            filename=getattr(module,'__file__',None)
            if not isinstance(filename,str) or Path(filename).resolve(strict=True)!=path:
                raise ClaimError('pipeline module imported from different root')
    # Revalidate every retained input, not just the three fixed source pins.
    # The input plan itself must originate in the authenticated RO materializer;
    # this is not an authorization to choose an arbitrary input inventory.
    rows=[r for r in record.get('resources',[]) if r.get('kind')=='reviewed-input-file']
    if not rows or not isinstance(values.get('reviewed_ro_materialization_plan_sha256'),str):
        raise ClaimError('RO materialization inventory missing')
    seen=set(); plan=[]
    for row in rows:
        meta=row.get('metadata') or {}; name=meta.get('source'); digest=meta.get('sha256'); size=meta.get('bytes')
        if (not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts
                or name in seen or row.get('path')!=str(root/name) or row.get('owned') is not True
                or row.get('disposition')!='retain' or row.get('status')!='retained'
                or not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or type(size) is not int or size<0
                or name not in inventory or (inventory[name] is not None and inventory[name]!=digest)):
            raise ClaimError('RO materialized resource invalid')
        path=root/name
        if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_size!=size or _sha(path)!=digest:
            raise ClaimError('RO materialized resource changed')
        seen.add(name); plan.append({'path':name,'sha256':digest,'bytes':size})
    if seen!=set(inventory): raise ClaimError('RO authenticated resource inventory incomplete')
    encoded=json.dumps(plan,ensure_ascii=False,separators=(',',':')).encode()
    if hashlib.sha256(encoded).hexdigest()!=values['reviewed_ro_materialization_plan_sha256']:
        raise ClaimError('RO materialization inventory differs from its ledger binding')
    return created


def run_reviewed_ro():
    parent=Path(os.environ['QA_EXECUTOR_ROOT']).resolve(strict=True)
    run_id=os.environ['QA_EXECUTOR_RUN_ID'];token=os.environ['QA_EXECUTOR_TOKEN']
    journal=f'var/jobs/{run_id}/receipt-intent.json'
    for attempt in range(300):
        try: ReceiptClaim.verify_admission(parent,run_id,token,journal); break
        except ClaimError as exc:
            if 'watchdog and child proof' not in str(exc) or attempt==299: raise
            time.sleep(.01)
    record=_read_private(parent/'var/jobs'/run_id/'retention.json')
    with ReceiptWorkspace(parent,run_id,record) as workspace:
        root=workspace.root; workspace.verify(); created=_verify_inputs(root,parent,record)
        from ro_ei_receipt_producer import prepare_reviewed_ro_payload,write_reviewed_ro_payload
        payload=prepare_reviewed_ro_payload(root,created_at=created)
        workspace.verify(); _verify_inputs(root,parent,record)
        with ReceiptClaim(parent,run_id,token,journal,payload['plan'],child_workspace=True) as claim:
            manifest,digest=write_reviewed_ro_payload(claim,payload)
        validation=validate_artifact(root,root/payload['plan']['manifest_path'])
        if validation.get('artifact_sha256')!=digest: raise ClaimError('RO receipt validation mismatch')
        workspace.verify(); _verify_inputs(root,parent,record)
        return {'publication':manifest['id'],'manifest_sha256':digest,'validation':validation,'preservation':{'status':'not_yet_proven_in_successor','target':'ro-rcro-ei'}}


if __name__=='__main__':
    raise SystemExit('Reviewed RO worker has no real-data CLI; explicit executor integration and verification required')
