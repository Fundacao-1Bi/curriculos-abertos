"""Verify completed receipt against its precommitted plan, without allocating data."""
import atexit, gzip, hashlib, json, sys
from pathlib import Path

root=Path(sys.argv[1]).resolve()
intent_path=Path(sys.argv[2]);intent=json.loads(intent_path.read_text())
workspace=None
if intent.get('schema')=='curriculos/receipt-intent-v4':
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
    from receipt_workspace import ReceiptWorkspace
    from receipt_claim import _read_private
    run=intent.get('run_id');expected=root/'var/jobs'/str(run)
    if intent_path.parent!=expected or intent_path.resolve()!=intent_path:raise ValueError('untrusted journal location')
    record=_read_private(expected/'retention.json')
    workspace=ReceiptWorkspace(root,run,record)
    atexit.register(workspace.close)
    info=workspace.root.stat();binding=intent.get('workspace')
    if (not isinstance(binding,dict) or binding!={'path':f'var/jobs/{run}/receipt-workspace',
            'device':str(info.st_dev),'inode':str(info.st_ino)}):raise ValueError('child workspace binding mismatch')
    root=workspace.root
elif intent.get('schema') not in ('curriculos/receipt-intent-v2','curriculos/receipt-intent-v3'):
    raise ValueError('unsupported intent version')
plan=json.loads(intent['plan_json'])
def canonical(value): return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def digest(data): return hashlib.sha256(data).hexdigest()
manifest=json.loads((root/plan['manifest_path']).read_bytes())
reserved={'format','id','item_count','source_count','relation_count','parts','content_identity'}
metadata={k:v for k,v in manifest.items() if k not in reserved}
if digest(canonical(metadata))!=plan['metadata_sha256'] or manifest['id']!=plan['publication'] or manifest['format']!='curriculos-abertos/sharded-v1': raise ValueError('manifest metadata differs from plan')
if manifest['item_count']!=plan['item_count'] or manifest['relation_count']!=plan['relation_count'] or manifest['source_count']!=len(metadata['sources']): raise ValueError('manifest counts differ from plan')
parts=manifest['parts']
if len(parts)!=len(plan['shards']): raise ValueError('shard count differs from plan')
collections={'items':hashlib.sha256(),'relations':hashlib.sha256()}
for part,spec in zip(parts,plan['shards']):
    if any(part[k]!=spec[k] for k in ('kind','path','records','decoded_bytes')): raise ValueError('shard differs from plan')
    path=root/spec['path']; compressed=hashlib.sha256(); compressed_size=0
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''): compressed.update(chunk); compressed_size+=len(chunk)
    if compressed_size!=part['bytes'] or compressed.hexdigest()!=part['sha256']: raise ValueError('compressed shard mismatch')
    decoded=hashlib.sha256(); count=size=0
    with gzip.open(path,'rb') as stream:
        while line:=stream.readline(8*1024*1024+1):
            count+=1;size+=len(line)
            if len(line)>8*1024*1024 or count>spec['records'] or size>spec['decoded_bytes']: raise ValueError('shard exceeds plan')
            decoded.update(line);collections[spec['kind']].update(line)
    if count!=spec['records'] or size!=spec['decoded_bytes'] or decoded.hexdigest()!=part['decoded_sha256']: raise ValueError('decoded shard mismatch')
for kind in collections:
    if collections[kind].hexdigest()!=plan[kind+'_jsonl_sha256']: raise ValueError('collection differs from plan')
identity={k:v for k,v in metadata.items() if k!='created_at'}
identity.update(items_jsonl_sha256=plan['items_jsonl_sha256'],relations_jsonl_sha256=plan['relations_jsonl_sha256'],item_count=plan['item_count'],relation_count=plan['relation_count'])
identity_hash=digest(canonical(identity))
if identity_hash!=plan['identity_payload_sha256'] or 'ca-'+identity_hash[:20]!=plan['publication']: raise ValueError('identity differs from plan')
content=manifest['content_identity']
if content.get('sha256')!=identity_hash or any(content.get(k+'_jsonl_sha256')!=plan[k+'_jsonl_sha256'] for k in collections): raise ValueError('manifest identity differs from plan')

if workspace: workspace.verify()
