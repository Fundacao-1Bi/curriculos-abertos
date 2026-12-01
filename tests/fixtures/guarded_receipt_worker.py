"""Synthetic QA watchdog child for guarded receipt integration testing only."""
import json
import os
from pathlib import Path
import sys
import time

PROJECT=Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'pipeline'))
sys.path.insert(0, str(PROJECT / 'pipeline/tests'))
from receipt_fixture_data import META, ITEM
from receipt_claim import ReceiptClaim
from receipt_guarded_writer import write_claimed_receipt
from receipt_resource_plan import plan_receipt_resources

root = Path(os.environ['QA_EXECUTOR_ROOT'])
run_id = os.environ['QA_EXECUTOR_RUN_ID']
token = os.environ['QA_EXECUTOR_TOKEN']
journal = f'var/jobs/{run_id}/receipt-intent.json'
# The watchdog writes the child proof immediately after spawning this process.
# Await the actual registered receipt, never infer identity from elapsed time.
for _ in range(300):
    record = json.loads((root/'var/jobs'/run_id/'retention.json').read_text())
    paths = [(r.get('metadata') or {}).get('watchdog_child_path') for r in record['resources']]
    if any(p and Path(p).is_file() and Path(p).stat().st_size for p in paths):
        break
    time.sleep(.01)
else:
    raise RuntimeError('watchdog child proof unavailable')
metadata=META
items=[ITEM]
plan=plan_receipt_resources(metadata,items,[])
with ReceiptClaim(root,run_id,token,journal,plan) as claim:
    if len(sys.argv) > 1 and sys.argv[1] == 'crash-after-claim':
        os._exit(77)
    manifest,digest=write_claimed_receipt(claim,metadata,items,[])
print(json.dumps({'publication':manifest['id'],'sha256':digest,'journal':journal}))
