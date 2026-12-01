"""Exercise the actual guarded bridge with a tiny synthetic ingestion module."""
import json,os,sys
from pathlib import Path
from types import SimpleNamespace
PROJECT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(PROJECT/'pipeline'));sys.path.insert(0,str(PROJECT/'pipeline/tests'))
from receipt_fixture_data import META,ITEM
import qa_source_receipt_worker as bridge
from qa_source_receipt_worker import fixed_outputs,run_guarded_ingest
import distribution
parent=Path(os.environ['QA_EXECUTOR_ROOT']);run=os.environ['QA_EXECUTOR_RUN_ID']
root=parent/'var/jobs'/run/'receipt-workspace' if 'child' in sys.argv[1:] else parent
class SyntheticIngestion:
    ROOT=root
    EXTRACTION_REVISION='fixture-v1'
    SCHEMA_VERSION='1.1.0'
    @staticmethod
    def runtime_identity():return {'fixture': True}
    @staticmethod
    def load_sources():return [{'id':'s','local_path':'source.pdf'}]
    @staticmethod
    def ingest(args):
        paths=fixed_outputs(root,run)
        def write_json(path,value):
            temp=Path(str(path)+'.tmp');temp.write_text(json.dumps(value));temp.replace(path)
        write_json(paths[0],{'state':'running'})
        if len(sys.argv)>1 and sys.argv[1]=='crash-before-writer':
            Path(str(paths[0])+'.tmp').write_text('{"state":"partial"}');os._exit(77)
        manifest,path,digest,pointer=distribution.write_publication(root,META,[ITEM],[],advertise=False)
        for output in paths[1:-1]:write_json(output,{'publication':manifest['id']})
        paths[-1].write_text('synthetic report\n')
        write_json(paths[0],{'state':'completed','artifact':str(path.relative_to(root)),'artifact_sha256':digest})
        return 0
args=SimpleNamespace(job_id=run,cached_only=True,force=False,base_artifact='fixture-base',base_publication='fixture-publication',source='s',uf=None,target_source_id=None)
if len(sys.argv)>1 and sys.argv[1]=='crash-after-claim':
    bridge.write_claimed_receipt=lambda *args:os._exit(77)
run_guarded_ingest(SyntheticIngestion,args)
