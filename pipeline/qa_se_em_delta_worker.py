"""Watchdog child entry for the explicitly pinned SE EM source receipt."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
import time

from receipt_claim import ClaimError, ReceiptClaim


def _producer_code_digest(root):
    from receipt_producer_fingerprint import FILES
    rows=[]
    for name in sorted(FILES):
        path=root/'pipeline'/name
        if not path.is_file() or path.is_symlink():
            raise ClaimError('Guarded producer file inventory changed')
        rows.append(f'{name}:{hashlib.sha256(path.read_bytes()).hexdigest()}\n')
    return hashlib.sha256(''.join(rows).encode()).hexdigest()


def run():
    parent=Path(os.environ['QA_EXECUTOR_ROOT']).resolve(strict=True)
    run_id=os.environ['QA_EXECUTOR_RUN_ID'];token=os.environ['QA_EXECUTOR_TOKEN']
    journal=f'var/jobs/{run_id}/receipt-intent.json'
    for attempt in range(300):
        try:
            ReceiptClaim.verify_admission(parent,run_id,token,journal)
            break
        except ClaimError as exc:
            if 'watchdog and child proof' not in str(exc) or attempt==299:
                raise
            time.sleep(.01)
    record=json.loads((parent/'var/jobs'/run_id/'retention.json').read_text())
    if record.get('kind')!='se-source-receipt':
        raise ClaimError('SE worker requires the isolated SE receipt admission kind')
    inputs=record.get('inputs',{})
    expected={'se_em_delta_request':'v1','se_em_base_sha256':'a8cf069baa289ac077d7fd5542ee22d189997ec96d7de152b883c59d60ba9147',
              'se_em_accumulator_sha256':'992938d51953be1157f031c7904f18b50a0a2611a31c367261abc043f8f4af84',
              'se_em_review_sha256':'a2a48845284ed8e75070e4ce90e70ccbc1afe7be246e93e9f9a24712a18cc9c1'}
    if any(inputs.get(key)!=value for key,value in expected.items()):
        raise ClaimError('QA ledger does not pin the exact SE EM request')
    if _producer_code_digest(parent)!=inputs.get('se_em_producer_code_sha256'):
        raise ClaimError('SE EM producer code differs from the admitted identity')
    created_at=inputs.get('se_em_created_at')
    if not isinstance(created_at,str) or not created_at.endswith('Z'):
        raise ClaimError('QA ledger has no canonical receipt creation time')
    from se_em_delta_receipt_producer import prepare_payload,write_payload
    payload=prepare_payload(parent,created_at)
    if _producer_code_digest(parent)!=inputs.get('se_em_producer_code_sha256'):
        raise ClaimError('SE EM producer code changed during preparation')
    with ReceiptClaim(parent,run_id,token,journal,payload['plan']) as claim:
        manifest,digest=write_payload(claim,payload)
    artifact=parent/payload['plan']['manifest_path']
    validation=__import__('validate_artifact').validate_artifact(parent,artifact)
    if validation.get('artifact_sha256')!=digest:
        raise ClaimError('Committed SE EM receipt failed artifact validation')
    if _producer_code_digest(parent)!=inputs.get('se_em_producer_code_sha256'):
        raise ClaimError('SE EM producer code changed before result commit')
    return {'publication':manifest['id'],'manifest_sha256':digest,'validation':validation,
            'target_item_count':payload['target_item_count'],'receipt_item_count':len(payload['items']),
            'context_source_ids':payload['context_source_ids'],'changed_item_ids':payload['changed_item_ids'],
            'portability':payload['portability'],'artifact':str(artifact.relative_to(parent)),
            'relation_count':len(payload['relations']),'national_release_ready':manifest['national_release_ready'],
            'coverage_rows':len(manifest['coverage']),'excluded_grouped_target_coverage_rows':manifest['reviewed_delta_provenance']['excluded_grouped_target_coverage_rows']}


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,separators=(',',':')))
