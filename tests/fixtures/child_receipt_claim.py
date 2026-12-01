"""Synthetic child receipt, invoked only under QaExecutor's watchdog."""
import hashlib, json, os, shutil, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'pipeline'),str(ROOT/'pipeline/tests')]
from receipt_claim import ReceiptClaim, ClaimError
from receipt_guarded_writer import write_claimed_receipt
from receipt_resource_plan import plan_receipt_resources
from receipt_fixture_data import META, ITEM
parent=Path(os.environ['QA_EXECUTOR_ROOT']);run=os.environ['QA_EXECUTOR_RUN_ID'];token=os.environ['QA_EXECUTOR_TOKEN']
journal=f'var/jobs/{run}/receipt-intent.json'
for attempt in range(300):
    try:ReceiptClaim.verify_admission(parent,run,token,journal);break
    except ClaimError as exc:
        if 'watchdog and child proof' not in str(exc) or attempt==299:raise
        time.sleep(.01)
plan=plan_receipt_resources(META,[ITEM],[])
with ReceiptClaim(parent,run,token,journal,plan,child_workspace=True) as claim:
    if len(sys.argv)>1 and sys.argv[1]=='crash':os._exit(78)
    write_claimed_receipt(claim,META,[ITEM],[])
    if len(sys.argv)>1 and sys.argv[1]=='tamper':
        shutil.copytree(claim.root/'data/bundles',parent/'data/bundles',dirs_exist_ok=True)
        path=claim.root/plan['manifest_path']
        payload=json.loads(path.read_bytes());payload['created_at']='tampered'
        altered=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        path.write_bytes(altered);(claim.root/plan['manifest_temporary_path']).write_bytes(altered)
        (claim.root/plan['manifest_checksum_path']).write_text(f"{hashlib.sha256(altered).hexdigest()}  {path.name}\n")
