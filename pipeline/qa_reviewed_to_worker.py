"""Admitted writer for the reviewed TO-EI payload; no data-running CLI.

A caller must reserve capacity and bind the reviewed inputs in the parent QA
ledger before the watchdog launches this module from its registered child.
The claim and intent remain under the parent's lease, and all output stays in
the registered child. This is not a national composition or acceptance gate.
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
from validate_artifact import validate_artifact
from reviewed_to_runtime_identity import capture as runtime_identity

_PINS={
 'base':('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'delta':('var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json','97db4be22c1a8d61c966df11a2dea4b0a19e3a3a9a22bf0dee7b804776e3b512'),
 'evidence':('docs/evidence/source-audit-to/progressive-core-20261105/soft-hyphen-delta-candidate.json','0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732'),
 'drafts':('var/jobs/to-ei-position-binding-20261105/unbound-sample-drafts-with-position.json','e640390190b627ba9bd48396680774062d6739db7f8b669d4f415f0901cdae18'),
}


def _sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda:stream.read(1024*1024),b''):digest.update(data)
    return digest.hexdigest()


def _pipeline_hash(pipeline):
    files=sorted(pipeline.glob('*.py'))
    if not files:raise ClaimError('empty reviewed pipeline')
    parts=[]
    for path in files:
        if path.resolve(strict=True)!=path or not path.is_file():raise ClaimError('unsafe reviewed code')
        parts.append(path.name+':'+_sha(path)+'\n')
    return hashlib.sha256(''.join(parts).encode()).hexdigest()


def _proof_inventory(root,base_path,draft_path):
    """Identify the PDF and every explicit proof pin carried by drafts."""
    base=json.loads(base_path.read_bytes());draft=json.loads(draft_path.read_bytes())
    sources=[s for s in base.get('sources',[]) if s.get('id')=='to-dct-ei']
    if len(sources)!=1 or not isinstance(draft.get('samples'),list):raise ClaimError('documentary inventory missing')
    pins={}
    def add(name,digest):
        if (not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts
                or not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest)):
            raise ClaimError('invalid documentary pin')
        if name in pins and pins[name]!=digest:raise ClaimError('conflicting documentary pin')
        pins[name]=digest
    def collect(value):
        if isinstance(value,list):
            for child in value:collect(child)
        elif isinstance(value,dict):
            if 'path' in value or 'sha256' in value:
                if set(value)!={'path','sha256'}:raise ClaimError('invalid documentary reference')
                add(value['path'],value['sha256'])
            else:
                for child in value.values():collect(child)
    add(sources[0].get('local_path'),sources[0].get('sha256'))
    for sample in draft['samples']:
        if not isinstance(sample,dict) or not isinstance(sample.get('position_attestation'),dict):
            raise ClaimError('position attestation missing')
        collect(sample['position_attestation'])
        if sample.get('typographic_equivalence'):collect(sample['typographic_equivalence'])
    for relative,expected in pins.items():
        path=root/relative
        if path.resolve(strict=True)!=path or not path.is_file() or _sha(path)!=expected:
            raise ClaimError('documentary proof changed')
    return sorted([list(pair) for pair in pins.items()])


def _verify_inputs(root,parent,record):
    values=record.get('inputs',{})
    if values.get('reviewed_to_request')!='to-ei-reviewed-v1' or values.get('receipt_child_workspace') is not True:
        raise ClaimError('reviewed TO was not admitted in a child workspace')
    budget=record.get('budget') or {};reserve=budget.get('reserve_bytes');required=budget.get('required_free_bytes')
    if type(reserve) is not int or type(required) is not int or reserve<20*1024**3 or required-reserve<4*1024**3:
        raise ClaimError('reviewed TO capacity reservation missing')
    created=values.get('reviewed_to_created_at')
    if not isinstance(created,str) or not created:raise ClaimError('reviewed TO creation time missing')
    for key,(relative,expected) in _PINS.items():
        if values.get('reviewed_to_'+key+'_path')!=relative or values.get('reviewed_to_'+key+'_sha256')!=expected:
            raise ClaimError('reviewed TO ledger binding mismatch')
        path=root/relative
        if path.resolve(strict=True)!=path or not path.is_file() or _sha(path)!=expected:
            raise ClaimError('reviewed TO input changed')
    proof_pins=_proof_inventory(root,root/_PINS['base'][0],root/_PINS['drafts'][0])
    if values.get('reviewed_to_proof_pins')!=json.dumps(proof_pins,ensure_ascii=False,separators=(',',':')):
        raise ClaimError('documentary inventory differs from ledger')
    pipeline=root/'pipeline'
    if pipeline.resolve(strict=True)!=pipeline or _pipeline_hash(pipeline)!=values.get('reviewed_to_pipeline_sha256'):
        raise ClaimError('reviewed TO pipeline changed')
    if not sys.path or Path(sys.path[0]).resolve(strict=True)!=pipeline:
        raise ClaimError('child pipeline must be first on import path')
    parent_pipeline=parent/'pipeline'
    if parent_pipeline.resolve(strict=True)!=parent_pipeline or not parent_pipeline.is_dir():
        raise ClaimError('parent pipeline unavailable')
    expected={p.name for p in parent_pipeline.glob('*.py')}
    if not expected or any(not (pipeline/name).is_file() or (pipeline/name).resolve(strict=True)!=pipeline/name for name in expected):
        raise ClaimError('child pipeline is incomplete')
    runtime=runtime_identity(parent)
    encoded=json.dumps(runtime,sort_keys=True,ensure_ascii=False,separators=(',',':'))
    if values.get('reviewed_to_runtime_identity')!=encoded:
        raise ClaimError('reviewed TO Python runtime differs from ledger')
    # Only the registered interpreter's exact dependency directories are
    # allowed under the parent. Local pipeline modules still have to come
    # from the child, and arbitrary parent paths remain forbidden.
    dependency_dirs={Path(runtime['purelib']),Path(runtime['platlib'])}
    for entry in sys.path[1:]:
        try:path=Path(entry or os.getcwd()).resolve(strict=True)
        except (OSError,ValueError):continue
        if path in dependency_dirs:continue
        if path==parent or (path.is_relative_to(parent) and not path.is_relative_to(root)):
            raise ClaimError('parent workspace is present in child import path')
    for path in pipeline.glob('*.py'):
        module=sys.modules.get(path.stem)
        if module is not None:
            filename=getattr(module,'__file__',None)
            if not isinstance(filename,str) or Path(filename).resolve(strict=True)!=path:
                raise ClaimError('pipeline module imported from different root')
    return created


def run_reviewed_to():
    """Prepare and write TO only as a watchdog child of the admitted run."""
    parent=Path(os.environ['QA_EXECUTOR_ROOT']).resolve(strict=True)
    run_id=os.environ['QA_EXECUTOR_RUN_ID'];token=os.environ['QA_EXECUTOR_TOKEN']
    journal=f'var/jobs/{run_id}/receipt-intent.json'
    for attempt in range(300):
        try:ReceiptClaim.verify_admission(parent,run_id,token,journal);break
        except ClaimError as exc:
            if 'watchdog and child proof' not in str(exc) or attempt==299:raise
            time.sleep(.01)
    record=_read_private(parent/'var/jobs'/run_id/'retention.json')
    with ReceiptWorkspace(parent,run_id,record) as workspace:
        root=workspace.root;workspace.verify()
        created=_verify_inputs(root,parent,record)
        # Import only after admission and after verifying the complete child tree.
        from to_ei_receipt_producer import prepare_reviewed_payload,write_reviewed_payload
        payload=prepare_reviewed_payload(root,created_at=created)
        workspace.verify();_verify_inputs(root,parent,record)
        with ReceiptClaim(parent,run_id,token,journal,payload['plan'],child_workspace=True) as claim:
            manifest,digest=write_reviewed_payload(claim,payload)
        path=root/payload['plan']['manifest_path']
        validation=validate_artifact(root,path)
        if validation.get('artifact_sha256')!=digest:raise ClaimError('reviewed TO receipt validation mismatch')
        workspace.verify();_verify_inputs(root,parent,record)
        return {'publication':manifest['id'],'manifest_sha256':digest,'validation':validation,
                'preservation':payload['preservation']}


if __name__=='__main__':
    raise SystemExit('Reviewed TO worker has no real-data CLI; use requires explicit executor integration and verification')
