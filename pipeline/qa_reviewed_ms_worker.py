"""Admitted MS-EI receipt worker; no standalone national-data CLI.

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

_PINS = {
    'base': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json', 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
    'delta': ('docs/evidence/source-audit-ms-ei/progressive-20261105/position-delta-proposal.json', '95743df01cf3cda163157772a14c8a47d2498511e6a879cbc92514aafbfb6091'),
    'binding': ('docs/evidence/source-audit-ms-ei/progressive-20261105/eca-census-sample-binding-v2.json', 'f017d4f7265582e40d1f6ea4dd1b4adcbb63c2559725afdc2cabd7283ec7dbc6'),
}
_REVIEWS = {
 'independent-binding-review.md':'158af6ff91822badf8307b9e094c816e5487716643112ee6136c28cdbc97942d',
 'independent-position-delta-review.md':'654cfe2e5d2afd7a8bab980f665db797e214a8e862d7fa02445480b8a2d67d38',
 'independent-sample-preservation-review.md':'9ece73d1fbcf597cf8a2bd8fce456aaef9d56b8ecea02ae45f5eb573cc2166e1',
 'independent-position-applicator-review.md':'88d1352156e3c9395d7d7611a2aba41c04c27bbec096c67aaa70aecd148f2c18',
 'independent-receipt-producer-review.md':'a83ea06b0e8ee338de1d31b282e358f29377d26f4e6fc288a434dd922d321297',
 'independent-receipt-scope-review.md':'a412a628de923be41ecc93fcdcb7d67ce0bab44b1739b3b41ec5c0d178fbe302',
}
_DOC='docs/evidence/source-audit-ms-ei/progressive-20261105/'

def _expected_inventory(base, binding, delta, pipeline_names):
    """Derive the exact inventory only from authenticated control documents."""
    result={name:digest for name,digest in _PINS.values()}
    def add(name,digest):
        if (not isinstance(name,str) or not name or Path(name).is_absolute()
                or any(x in ('','.','..') for x in name.split('/'))
                or not isinstance(digest,str) or len(digest)!=64
                or any(c not in '0123456789abcdef' for c in digest)
                or (name in result and result[name]!=digest)):
            raise ClaimError('invalid authenticated inventory')
        result[name]=digest
    for name,digest in _REVIEWS.items(): add(_DOC+name,digest)
    if set(binding.get('inputs',{}))!={'bundle','pdf','adapter','census','tables','history','peer'}:
        raise ClaimError('MS documentary inventory differs')
    for item in binding['inputs'].values(): add(item['path'],item['sha256'])
    add(_DOC+'bind_ms_ei.py',binding['script_sha256'])
    add(_DOC+'prepare_position_delta.py',delta['script_sha256'])
    add(base['schema_path'],base['schema_sha256'])
    for part in base['parts']: add(part['path'],part['sha256'])
    # Python source hashes are authenticated by the separately reviewed aggregate.
    return result | {f'pipeline/{name}':None for name in pipeline_names}


def _verify_inputs(root, parent, record):
    values=record.get('inputs', {})
    if values.get('reviewed_ms_request')!='ms-ei-reviewed-v1' or values.get('receipt_child_workspace') is not True:
        raise ClaimError('MS reviewed request not admitted')
    budget=record.get('budget') or {}; reserve=budget.get('reserve_bytes'); required=budget.get('required_free_bytes')
    if type(reserve) is not int or type(required) is not int or reserve<20*1024**3 or required-reserve<4*1024**3:
        raise ClaimError('MS receipt capacity reservation missing')
    created=values.get('reviewed_ms_created_at')
    if not isinstance(created,str) or not created: raise ClaimError('MS creation time missing')
    for key,(name,expected) in _PINS.items():
        path=root/name
        if (values.get('reviewed_ms_'+key+'_path')!=name or values.get('reviewed_ms_'+key+'_sha256')!=expected
                or path.resolve(strict=True)!=path or not path.is_file() or _sha(path)!=expected):
            raise ClaimError('MS reviewed input differs')
    pipeline=root/'pipeline'
    if pipeline.resolve(strict=True)!=pipeline or _pipeline_hash(pipeline)!=values.get('reviewed_ms_pipeline_sha256'):
        raise ClaimError('MS reviewed pipeline changed')
    if not sys.path or Path(sys.path[0]).resolve(strict=True)!=pipeline:
        raise ClaimError('child pipeline must be first on import path')
    parent_pipeline=parent/'pipeline'
    if parent_pipeline.resolve(strict=True)!=parent_pipeline or not parent_pipeline.is_dir():
        raise ClaimError('parent pipeline unavailable')
    expected={p.name for p in parent_pipeline.glob('*.py')}
    if not expected or any(not (pipeline/name).is_file() or (pipeline/name).resolve(strict=True)!=pipeline/name for name in expected):
        raise ClaimError('child pipeline incomplete')
    try:
        base=json.loads((root/_PINS['base'][0]).read_text())
        binding=json.loads((root/_PINS['binding'][0]).read_text())
        delta=json.loads((root/_PINS['delta'][0]).read_text())
        inventory=_expected_inventory(base,binding,delta,expected)
    except (KeyError,TypeError,ValueError) as exc:
        raise ClaimError('MS authenticated inventory invalid') from exc
    runtime=runtime_identity(parent)
    if values.get('reviewed_ms_runtime_identity')!=json.dumps(runtime,sort_keys=True,ensure_ascii=False,separators=(',',':')):
        raise ClaimError('MS runtime differs from ledger')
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
    # The input plan itself must originate in the authenticated MS materializer;
    # this is not an authorization to choose an arbitrary input inventory.
    rows=[r for r in record.get('resources',[]) if r.get('kind')=='reviewed-input-file']
    if not rows or not isinstance(values.get('reviewed_ms_materialization_plan_sha256'),str):
        raise ClaimError('MS materialization inventory missing')
    seen=set(); plan=[]
    for row in rows:
        meta=row.get('metadata') or {}; name=meta.get('source'); digest=meta.get('sha256'); size=meta.get('bytes')
        if (not isinstance(name,str) or not name or Path(name).is_absolute() or '..' in Path(name).parts
                or name in seen or row.get('path')!=str(root/name) or row.get('owned') is not True
                or row.get('disposition')!='retain' or row.get('status')!='retained'
                or not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest) or type(size) is not int or size<0
                or name not in inventory or (inventory[name] is not None and inventory[name]!=digest)):
            raise ClaimError('MS materialized resource invalid')
        path=root/name
        if path.resolve(strict=True)!=path or not path.is_file() or path.stat().st_size!=size or _sha(path)!=digest:
            raise ClaimError('MS materialized resource changed')
        seen.add(name); plan.append({'path':name,'sha256':digest,'bytes':size})
    if seen!=set(inventory): raise ClaimError('MS authenticated resource inventory incomplete')
    encoded=json.dumps(plan,ensure_ascii=False,separators=(',',':')).encode()
    if hashlib.sha256(encoded).hexdigest()!=values['reviewed_ms_materialization_plan_sha256']:
        raise ClaimError('MS materialization inventory differs from its ledger binding')
    return created


def run_reviewed_ms():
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
        from ms_ei_receipt_producer import prepare_reviewed_ms_payload,write_reviewed_ms_payload
        payload=prepare_reviewed_ms_payload(root,created_at=created)
        workspace.verify(); _verify_inputs(root,parent,record)
        with ReceiptClaim(parent,run_id,token,journal,payload['plan'],child_workspace=True) as claim:
            manifest,digest=write_reviewed_ms_payload(claim,payload)
        validation=validate_artifact(root,root/payload['plan']['manifest_path'])
        if validation.get('artifact_sha256')!=digest: raise ClaimError('MS receipt validation mismatch')
        workspace.verify(); _verify_inputs(root,parent,record)
        return {'publication':manifest['id'],'manifest_sha256':digest,'validation':validation,'preservation':payload['preservation']}


if __name__=='__main__':
    raise SystemExit('Reviewed MS worker has no real-data CLI; explicit executor integration and verification required')
