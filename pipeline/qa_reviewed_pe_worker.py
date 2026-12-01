"""Admitted PE-EI receipt worker; no standalone national-data CLI.

The caller must bind the reviewed source request, materialize and register its
inputs, reserve capacity, and launch this worker under the parent watchdog.
"""
from __future__ import annotations
import hashlib
import json
import os
import stat
import sys
import time
from pathlib import Path

from receipt_claim import ReceiptClaim, ClaimError, _read_private
from receipt_workspace import ReceiptWorkspace
from reviewed_to_runtime_identity import capture as runtime_identity
from validate_artifact import validate_artifact
from mt_ei_authenticated_base import _read_verified

_PINS = {
 'base': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'delta': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/position-delta-proposal.json','0a396be9182dca679c6582b84b9de39b7568e2ae2a6f3dd1798014a758496ec6'),
 'binding': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/post-delta-sample-binding.json','e9b94d6760209d4d510d845f9d20d171cd28d9c417d5f7ced3b128033f450a89'),
 'draft': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/missing-hierarchy-delta-draft-v2-20261105.json','e0c48ea9eb55e8881948e6f9d81ab6c10214c10ee609796c37bc6f6eb5d5d7f9'),
 'pdf': ('data/raw/PE/pe-curriculo-ei.pdf','a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
}

def _sha(path, *, limit=64 * 1024**2):
    """Hash a bounded regular file without blocking on a substituted FIFO.

    This proves the bytes read through this descriptor only. The caller still
    needs workspace isolation against changed ancestors or later writes.
    """
    path=Path(path)
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size>limit:
            raise ClaimError('PE input size or type invalid')
        digest=hashlib.sha256();count=0
        while True:
            data=os.read(fd,min(1024*1024,limit+1-count))
            if not data: break
            count+=len(data)
            if count>limit: raise ClaimError('PE input exceeds bound')
            digest.update(data)
        after=os.fstat(fd);current=os.stat(path,follow_symlinks=False)
        signature=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if signature(before)!=signature(after) or signature(after)!=signature(current) or count!=before.st_size:
            raise ClaimError('PE input changed during read')
        return digest.hexdigest()
    finally:
        os.close(fd)

def _pipeline_hash(pipeline):
    files=sorted(pipeline.glob('*.py'))
    if not files: raise ClaimError('empty reviewed pipeline')
    parts=[]
    for path in files:
        if path.resolve(strict=True)!=path or not path.is_file(): raise ClaimError('unsafe reviewed code')
        parts.append(path.name+':'+_sha(path)+'\n')
    return hashlib.sha256(''.join(parts).encode()).hexdigest()

def _authenticated_manifest(root, name, expected):
    """Parse the exact bounded bytes that passed the manifest pin."""
    try:
        return json.loads(_read_verified(root, name, expected, None, 64 * 1024**2))
    except (OSError, ValueError, TypeError) as exc:
        raise ClaimError('PE authenticated inventory invalid') from exc

def _expected_inventory(base, pipeline_names):
    result={name:digest for name,digest in _PINS.values()}
    def add(name,digest):
        if (not isinstance(name,str) or not name or '\\' in name or Path(name).is_absolute()
                or any(x in ('','.','..') for x in name.split('/'))
                or not isinstance(digest,str) or len(digest)!=64
                or any(c not in '0123456789abcdef' for c in digest)
                or (name in result and result[name]!=digest)):
            raise ClaimError('invalid authenticated inventory')
        result[name]=digest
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


def _verify_inputs(root, parent, record):
    values=record.get('inputs', {})
    if record.get('kind') != 'reviewed-pe' or values.get('reviewed_pe_request')!='pe-ei-reviewed-v1' or values.get('receipt_child_workspace') is not True:
        raise ClaimError('PE reviewed request not admitted')
    budget=record.get('budget') or {}; reserve=budget.get('reserve_bytes'); required=budget.get('required_free_bytes')
    if type(reserve) is not int or type(required) is not int or reserve<20*1024**3 or required-reserve<4*1024**3:
        raise ClaimError('PE receipt capacity reservation missing')
    created=values.get('reviewed_pe_created_at')
    if not isinstance(created,str) or not created: raise ClaimError('PE creation time missing')
    base = None
    for key,(name,expected) in _PINS.items():
        path=root/name
        if values.get('reviewed_pe_'+key+'_path')!=name or values.get('reviewed_pe_'+key+'_sha256')!=expected:
            raise ClaimError('PE reviewed input differs')
        if key == 'base':
            # Parse exactly the bytes whose SHA was checked. Reopening this
            # manifest between hashing and parsing could change the expected
            # resource inventory even though the original digest matched.
            base = _authenticated_manifest(root, name, expected)
        elif path.resolve(strict=True)!=path or not path.is_file() or _sha(path)!=expected:
            raise ClaimError('PE reviewed input differs')
    pipeline=root/'pipeline'
    if pipeline.resolve(strict=True)!=pipeline or _pipeline_hash(pipeline)!=values.get('reviewed_pe_pipeline_sha256'):
        raise ClaimError('PE reviewed pipeline changed')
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
        raise ClaimError('PE authenticated inventory invalid') from exc
    runtime=runtime_identity(parent)
    if values.get('reviewed_pe_runtime_identity')!=json.dumps(runtime,sort_keys=True,ensure_ascii=False,separators=(',',':')):
        raise ClaimError('PE runtime differs from ledger')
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
    # The input plan itself must originate in the authenticated PE materializer;
    # this is not an authorization to choose an arbitrary input inventory.
    rows=[r for r in record.get('resources',[]) if r.get('kind')=='reviewed-input-file']
    if not rows or not isinstance(values.get('reviewed_pe_materialization_plan_sha256'),str):
        raise ClaimError('PE materialization inventory missing')
    seen=set(); plan=[]
    for row in rows:
        meta=row.get('metadata') or {}; name=meta.get('source'); digest=meta.get('sha256'); size=meta.get('bytes')
        if (not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts
                or name in seen or row.get('path')!=str(root/name) or row.get('owned') is not True
                or row.get('disposition')!='retain' or row.get('status')!='retained'
                or not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or type(size) is not int or size<0
                or name not in inventory or (inventory[name] is not None and inventory[name]!=digest)):
            raise ClaimError('PE materialized resource invalid')
        path=root/name
        if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_size!=size or _sha(path)!=digest:
            raise ClaimError('PE materialized resource changed')
        seen.add(name); plan.append({'path':name,'sha256':digest,'bytes':size})
    if seen!=set(inventory): raise ClaimError('PE authenticated resource inventory incomplete')
    encoded=json.dumps(plan,ensure_ascii=False,separators=(',',':')).encode()
    if hashlib.sha256(encoded).hexdigest()!=values['reviewed_pe_materialization_plan_sha256']:
        raise ClaimError('PE materialization inventory differs from its ledger binding')
    return created


def run_reviewed_pe():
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
        from pe_ei_receipt_producer import prepare_reviewed_pe_payload,write_reviewed_pe_payload
        payload=prepare_reviewed_pe_payload(root,created_at=created)
        workspace.verify(); _verify_inputs(root,parent,record)
        with ReceiptClaim(parent,run_id,token,journal,payload['plan'],child_workspace=True) as claim:
            manifest,digest=write_reviewed_pe_payload(claim,payload)
        validation=validate_artifact(root,root/payload['plan']['manifest_path'])
        if validation.get('artifact_sha256')!=digest: raise ClaimError('PE receipt validation mismatch')
        workspace.verify(); _verify_inputs(root,parent,record)
        return {'publication':manifest['id'],'manifest_sha256':digest,'validation':validation,'preservation':{'status':'not_yet_proven_in_successor','target':'pe-curriculo-ei'}}


if __name__=='__main__':
    raise SystemExit('Reviewed PE worker has no real-data CLI; explicit executor integration and verification required')
