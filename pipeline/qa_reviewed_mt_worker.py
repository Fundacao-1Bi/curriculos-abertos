"""Admitted MT-EI receipt worker; no standalone national-data CLI.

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

def _sha(path, *, limit=64 * 1024**2):
    """Hash the opened regular file within a bound; isolation is still required."""
    path=Path(path)
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
    try:
        before=os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size>limit:
            raise ClaimError('MT input size or type invalid')
        digest=hashlib.sha256();count=0
        while True:
            data=os.read(fd,min(1024*1024,limit+1-count))
            if not data: break
            count+=len(data)
            if count>limit: raise ClaimError('MT input exceeds bound')
            digest.update(data)
        after=os.fstat(fd);current=os.stat(path,follow_symlinks=False)
        signature=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
        if signature(before)!=signature(after) or signature(after)!=signature(current) or count!=before.st_size:
            raise ClaimError('MT input changed during read')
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

_PINS = {
 'base': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'delta': ('docs/evidence/source-audit-mt-ei-progressive-20261105/page43-six-items-draft-v2.json','732aa5d2c086f754aec10a4d62a9cb9053cf8042c105b4992b4093165483cc66'),
 'age_delta': ('docs/evidence/source-audit-mt-ei-progressive-20261105/existing-age-delta-draft-v2-20261105.json','031a5be67889367e6571fc4c0c3d12cbd5258d53adff9986b9cfa809765897e7'),
 'pdf': ('data/raw/MT/mt-drc-ei-primario-2018.pdf','2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c'),
 'proposal': ('docs/evidence/source-audit-mt-ei-progressive-20261105/page43-six-proposal.json','41ea1bbbeffed6c9a150c1a8bd88146a2e4e90ab0652e8e02f4596e85c59b5c2'),
 'inventory': ('docs/evidence/source-audit-mt-ei-progressive-20261105/global-reference-inventory-20261105.json','b7fd01201841632e19b4fceb17c58dd385d637290ebb05cd2ca7dd5a8533e69f'),
 'relation_audit': ('docs/evidence/source-audit-mt-ei-progressive-20261105/relation-scope-audit-v2-20261105.json','9a0e9a298211ead8e05f2504c87e92379253fee9990fbd34ef1201735936fa12'),
 'relation_plan': ('docs/evidence/source-audit-mt-ei-progressive-20261105/relation-preservation-plan-20261105.json','52d51139261975adc64f6eabb160e0931a825901f6e03bf9796258187c8e7838'),
}

def _expected_inventory(base, pipeline_names):
    result={name:digest for name,digest in _PINS.values()}
    if len(result)!=len(_PINS): raise ClaimError('duplicate reviewed controls')
    def add(name,digest):
        if (not isinstance(name,str) or not name or '\\' in name or Path(name).is_absolute()
                or any(x in ('','.','..') for x in name.split('/'))
                or not isinstance(digest,str) or len(digest)!=64
                or any(c not in '0123456789abcdef' for c in digest)
                or (name in result and result[name]!=digest)):
            raise ClaimError('invalid authenticated inventory')
        result[name]=digest
    if base['schema_path'] in result: raise ClaimError('schema collides with reviewed controls')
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
    """Parse the bounded bytes authenticated by the same manifest read."""
    try:
        return json.loads(_read_verified(root, name, expected, None, 64 * 1024**2))
    except (OSError, ValueError, TypeError) as exc:
        raise ClaimError('MT authenticated inventory invalid') from exc


def _verify_inputs(root, parent, record):
    values=record.get('inputs', {})
    if record.get('kind') != 'reviewed-mt' or values.get('reviewed_mt_request')!='mt-ei-reviewed-v1' or values.get('receipt_child_workspace') is not True:
        raise ClaimError('MT reviewed request not admitted')
    budget=record.get('budget') or {}; reserve=budget.get('reserve_bytes'); required=budget.get('required_free_bytes')
    if type(reserve) is not int or type(required) is not int or reserve<20*1024**3 or required-reserve<4*1024**3:
        raise ClaimError('MT receipt capacity reservation missing')
    created=values.get('reviewed_mt_created_at')
    if not isinstance(created,str) or not created: raise ClaimError('MT creation time missing')
    base = None
    for key,(name,expected) in _PINS.items():
        path=root/name
        if values.get('reviewed_mt_'+key+'_path')!=name or values.get('reviewed_mt_'+key+'_sha256')!=expected:
            raise ClaimError('MT reviewed input differs')
        if key == 'base':
            base = _authenticated_manifest(root, name, expected)
        elif path.resolve(strict=True)!=path or not path.is_file() or _sha(path)!=expected:
            raise ClaimError('MT reviewed input differs')
    pipeline=root/'pipeline'
    if pipeline.resolve(strict=True)!=pipeline or _pipeline_hash(pipeline)!=values.get('reviewed_mt_pipeline_sha256'):
        raise ClaimError('MT reviewed pipeline changed')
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
        raise ClaimError('MT authenticated inventory invalid') from exc
    runtime=runtime_identity(parent)
    if values.get('reviewed_mt_runtime_identity')!=json.dumps(runtime,sort_keys=True,ensure_ascii=False,separators=(',',':')):
        raise ClaimError('MT runtime differs from ledger')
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
    # The input plan itself must originate in the authenticated MT materializer;
    # this is not an authorization to choose an arbitrary input inventory.
    rows=[r for r in record.get('resources',[]) if r.get('kind')=='reviewed-input-file']
    if not rows or not isinstance(values.get('reviewed_mt_materialization_plan_sha256'),str):
        raise ClaimError('MT materialization inventory missing')
    seen=set(); plan=[]
    for row in rows:
        meta=row.get('metadata') or {}; name=meta.get('source'); digest=meta.get('sha256'); size=meta.get('bytes')
        if (not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts
                or name in seen or row.get('path')!=str(root/name) or row.get('owned') is not True
                or row.get('disposition')!='retain' or row.get('status')!='retained'
                or not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or type(size) is not int or size<0
                or name not in inventory or (inventory[name] is not None and inventory[name]!=digest)):
            raise ClaimError('MT materialized resource invalid')
        path=root/name
        if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_size!=size or _sha(path)!=digest:
            raise ClaimError('MT materialized resource changed')
        seen.add(name); plan.append({'path':name,'sha256':digest,'bytes':size})
    if seen!=set(inventory): raise ClaimError('MT authenticated resource inventory incomplete')
    encoded=json.dumps(plan,ensure_ascii=False,separators=(',',':')).encode()
    if hashlib.sha256(encoded).hexdigest()!=values['reviewed_mt_materialization_plan_sha256']:
        raise ClaimError('MT materialization inventory differs from its ledger binding')
    return created


def run_reviewed_mt():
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
        from mt_ei_receipt_producer import prepare_reviewed_mt_payload,write_reviewed_mt_payload
        payload=prepare_reviewed_mt_payload(root,created_at=created)
        workspace.verify(); _verify_inputs(root,parent,record)
        with ReceiptClaim(parent,run_id,token,journal,payload['plan'],child_workspace=True) as claim:
            manifest,digest=write_reviewed_mt_payload(claim,payload)
        validation=validate_artifact(root,root/payload['plan']['manifest_path'])
        if validation.get('artifact_sha256')!=digest: raise ClaimError('MT receipt validation mismatch')
        workspace.verify(); _verify_inputs(root,parent,record)
        return {'publication':manifest['id'],'manifest_sha256':digest,'validation':validation,'preservation':{'status':'not_yet_proven_in_successor','target':'mt-drc-ei-primario-2018'}}


if __name__=='__main__':
    raise SystemExit('Reviewed MT worker has no real-data CLI; explicit executor integration and verification required')
