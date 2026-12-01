"""Experimental source-receipt bridge; no real-data CLI is enabled yet.

The executor must predeclare every fixed output and the receipt journal. The
producer may only use cached inputs and an explicitly pinned source and base.
"""
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from contextlib import ExitStack
from types import ModuleType

import distribution
from receipt_claim import ReceiptClaim, ClaimError
from receipt_workspace import ReceiptWorkspace
from receipt_guarded_writer import write_claimed_receipt
from receipt_producer_fingerprint import guarded_producer_fingerprint
from receipt_resource_plan import plan_receipt_resources
from receipt_input_snapshot import verify as verify_input_snapshot
from validate_artifact import validate_artifact


def fixed_outputs(root, run_id):
    return [root/'var/jobs'/f'{run_id}{suffix}' for suffix in ('.json','-coverage.json','-samples.json','-summary.json','-coverage.md')]

def temporary_outputs(root, run_id):
    return [Path(str(path)+'.tmp') for path in fixed_outputs(root,run_id) if path.suffix=='.json']

def verify_real_ingestion_origin(ingestion,root,parent):
    """Refuse a real ingest imported from another tree or with stale defaults.

    A real child process must import its whole pipeline from the registered
    child before executing this bridge. Synthetic fixture objects are handled
    separately and are not proof of real ingestion.
    """
    if not isinstance(ingestion,ModuleType):raise ClaimError('real ingestion must be a module')
    pipeline=root/'pipeline'
    if not sys.path or Path(sys.path[0]).resolve(strict=True)!=pipeline:
        raise ClaimError('registered pipeline must be first on the import path')
    parent_pipeline=parent/'pipeline'
    if not parent_pipeline.is_dir() or parent_pipeline.resolve(strict=True)!=parent_pipeline:
        raise ClaimError('parent pipeline inventory unavailable')
    expected={path.name for path in parent_pipeline.glob('*.py')}
    if not expected or any(not (pipeline/name).is_file() or (pipeline/name).resolve(strict=True)!=pipeline/name for name in expected):
        raise ClaimError('child pipeline is missing a parent pipeline module')
    for entry in sys.path[1:]:
        if not entry:entry=os.getcwd()
        try:path=Path(entry).resolve(strict=True)
        except (OSError,ValueError):continue
        if root!=parent and (path==parent or (path.is_relative_to(parent) and not path.is_relative_to(root))):
            raise ClaimError('parent workspace is present in child import path')
    # Guard both already-loaded and future imports of every local module. A
    # preloaded parent module would otherwise survive the new sys.path order.
    for local in pipeline.glob('*.py'):
        module=sys.modules.get(local.stem)
        if module is None:continue
        filename=getattr(module,'__file__',None)
        if not isinstance(filename,str) or Path(filename).resolve(strict=True)!=local:
            raise ClaimError('pipeline module preloaded outside registered root: '+local.stem)
    names=('runtime','distribution','receipt_claim','receipt_workspace','receipt_guarded_writer',
           'receipt_resource_plan','receipt_input_snapshot','receipt_producer_fingerprint','validate_artifact')
    modules={'ingest':ingestion,'qa_source_receipt_worker':sys.modules.get(__name__),
             **{name:sys.modules.get(name) for name in names}}
    for name,module in modules.items():
        filename=getattr(module,'__file__',None)
        if not isinstance(filename,str) or Path(filename).resolve(strict=True)!=pipeline/(name+'.py'):
            raise ClaimError('real ingestion module loaded outside registered root: '+name)
    if (Path(ingestion.ROOT)!=root or getattr(ingestion.safe_path,'__defaults__',None)!=(root,)
            or Path(sys.modules['runtime'].ROOT)!=pipeline):
        raise ClaimError('real ingestion retained a different root at import')

def verify_inputs(root,record,ingestion,args):
    inputs=record.get('inputs',{})
    if (inputs.get('receipt_source')!=args.source or inputs.get('receipt_base_publication')!=args.base_publication
            or inputs.get('receipt_base_artifact')!=args.base_artifact or getattr(args,'reconciliation_root',None)):
        raise ClaimError('request differs from pinned inputs or uses an unpinned overlay')
    if inputs.get('receipt_child_workspace') is True:
        pipeline=root/'pipeline'
        if pipeline.resolve(strict=True)!=pipeline or not pipeline.is_dir():raise ClaimError('unsafe child pipeline')
        files=sorted(pipeline.glob('*.py'))
        if not files:raise ClaimError('child pipeline is empty')
        lines=[]
        for path in files:
            if path.resolve(strict=True)!=path or not path.is_file():raise ClaimError('unsafe child code')
            lines.append(path.name+':'+hashlib.sha256(path.read_bytes()).hexdigest()+'\n')
        digest=hashlib.sha256(''.join(lines).encode()).hexdigest()
        if digest!=inputs.get('receipt_pipeline_sha256'):raise ClaimError('pinned child code changed')
    paths={}
    for key in ('base_artifact','source_artifact','cache','cache_checksum','input_snapshot'):
        value=inputs.get('receipt_'+key);expected=inputs.get('receipt_'+key+'_sha256')
        if not isinstance(value,str) or not isinstance(expected,str) or len(expected)!=64:raise ClaimError('missing input binding')
        path=root/value
        if path.resolve()!=path or not path.is_file() or not path.is_relative_to(root):raise ClaimError('unsafe pinned input')
        digest=hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
        if digest.hexdigest()!=expected:raise ClaimError('pinned input changed')
        paths[key]=path
    try:
        snapshot=json.loads(paths['input_snapshot'].read_text())
        if (snapshot.get('source')!=args.source or snapshot.get('base_artifact')!=args.base_artifact
                or snapshot.get('schema_path')!=f'data/schema/{ingestion.SCHEMA_VERSION}.json'
                or snapshot.get('cache_path')!=inputs.get('receipt_cache')):
            raise ClaimError('receipt input snapshot target mismatch')
        verify_input_snapshot(root,snapshot,ingestion.runtime_identity())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ClaimError('receipt input snapshot invalid or changed') from exc
    selected=[source for source in ingestion.load_sources() if source.get('id')==args.source]
    if len(selected)!=1 or root/selected[0].get('local_path','')!=paths['source_artifact']:raise ClaimError('registered source differs from pinned source artifact')
    expected_cache=root/'data/extracted'/f"{inputs['receipt_source_artifact_sha256']}-{ingestion.EXTRACTION_REVISION}.json"
    if paths['cache']!=expected_cache or paths['cache_checksum']!=Path(str(expected_cache)+'.sha256'):raise ClaimError('pinned cache does not match source and revision')


def run_guarded_ingest(ingestion, args):
    parent=Path(os.environ['QA_EXECUTOR_ROOT']).resolve(strict=True)
    run_id=os.environ['QA_EXECUTOR_RUN_ID']; token=os.environ['QA_EXECUTOR_TOKEN']
    if args.job_id!=run_id or not args.cached_only or args.force or not args.base_artifact or not args.base_publication or not args.source or args.uf or args.target_source_id:
        raise ClaimError('cached source and pinned base are required')
    journal=f'var/jobs/{run_id}/receipt-intent.json'
    # Child proof can be written just after process spawn; authenticate before
    # creating checkpoints or evaluating any corpus input.
    for attempt in range(300):
        try:ReceiptClaim.verify_admission(parent,run_id,token,journal);break
        except ClaimError as exc:
            if 'watchdog and child proof' not in str(exc) or attempt==299:raise
            time.sleep(.01)
    record=json.loads((parent/'var/jobs'/run_id/'retention.json').read_text())
    child=record.get('inputs',{}).get('receipt_child_workspace',False)
    if type(child) is not bool:raise ClaimError('invalid receipt workspace selector')
    with ExitStack() as stack:
        workspace=None
        if child:
            workspace=stack.enter_context(ReceiptWorkspace(parent,run_id,record))
        root=workspace.root if workspace else parent
        if Path(ingestion.ROOT).resolve(strict=True)!=root:raise ClaimError('ingestion root differs from registered receipt root')
        return _run_guarded_ingest(ingestion,args,parent,root,run_id,token,journal,record,workspace)


def _run_guarded_ingest(ingestion,args,parent,root,run_id,token,journal,record,workspace):
    def verify_workspace():
        if workspace:workspace.verify()
    verify_workspace()
    if isinstance(ingestion,ModuleType):verify_real_ingestion_origin(ingestion,root,parent)
    verify_inputs(root,record,ingestion,args)
    for path in fixed_outputs(root,run_id)+temporary_outputs(root,run_id):
        rows=[r for r in record['resources'] if r.get('kind')=='receipt-job-output' and r.get('path')==str(path) and r.get('owned') is True and r.get('disposition')=='retain' and r.get('status')=='planned']
        if len(rows)!=1 or os.path.lexists(path):raise ClaimError('fixed job output not exclusively predeclared')
    called=False
    original=distribution.write_publication
    def guarded(output_root,metadata,items,relations,advertise=True):
        nonlocal called
        if called or Path(output_root).resolve()!=root or advertise or metadata.get('publication_kind')!='source_update_receipt' or metadata.get('target_source_ids')!=[args.source]:
            raise ClaimError('unexpected receipt producer request')
        verify_workspace();verify_inputs(root,record,ingestion,args)
        called=True
        metadata=dict(metadata)
        metadata['guarded_receipt_producer']=guarded_producer_fingerprint(root/metadata['schema_path'])
        plan=plan_receipt_resources(metadata,items,relations)
        with ReceiptClaim(parent,run_id,token,journal,plan,child_workspace=bool(workspace)) as claim:
            manifest,digest=write_claimed_receipt(claim,metadata,items,relations)
        path=root/plan['manifest_path']
        validation=validate_artifact(root,path)
        if validation['artifact_sha256']!=digest:raise ClaimError('post-write receipt validation mismatch')
        pointer={'validation':validation,'total_compressed_bytes':sum(p['bytes'] for p in manifest['parts']),'total_decoded_bytes':sum(p['decoded_bytes'] for p in manifest['parts'])}
        return manifest,path,digest,pointer
    distribution.write_publication=guarded
    try:result=ingestion.ingest(args)
    finally:distribution.write_publication=original
    verify_workspace();verify_inputs(root,record,ingestion,args)
    if result!=0 or not called or any(not path.is_file() for path in fixed_outputs(root,run_id)):
        raise ClaimError('ingestion did not complete every declared output')
    return result


if __name__=='__main__':
    raise SystemExit('Experimental bridge: real ingestion is disabled pending integration review')
