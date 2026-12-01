/** Fixed watchdog child for reviewed input copies. It has no standalone mode:
 * the lease, owner, supervisor, workspace and each copy intent are checked
 * before any file is created. The owner retains all resources on failure. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readSync,realpathSync} from 'node:fs';
import {dirname,join,resolve} from 'node:path';
import {execFileSync} from 'node:child_process';
import {processIdentity} from './qa-executor';
import {readPrivateProof} from './qa-private-proof';
import {assertBarrierCodeIdentity} from './qa-runtime-code-identity';
import {copyReviewedFile,verifyReviewedCopy,type ReviewedFile} from './qa-reviewed-copy-file';
import {reviewedCopyBytes} from './qa-reviewed-copy-plan';
import {expectedDfPlanInventory,validateDfCopyInventory} from './qa-reviewed-df-plan';

type Pid={pid:number;start:string;host:string};
const same=(a:Pid|null,b:Pid|undefined)=>!!a&&!!b&&a.pid===b.pid&&a.start===b.start&&a.host===b.host;
const read=(p:string)=>JSON.parse(readPrivateProof(p).toString('utf8'));
const ps=(pid:number,field:string)=>Number(execFileSync('ps',['-p',String(pid),'-o',`${field}=`],{encoding:'utf8',timeout:5000}).trim());
const digest=(s:string)=>createHash('sha256').update(s).digest('hex');
async function main(){
 const root=realpathSync(process.env.QA_EXECUTOR_ROOT??''),run=process.env.QA_EXECUTOR_RUN_ID??'',token=process.env.QA_EXECUTOR_TOKEN??'';
 assert.match(run,/^qa-reviewed-(?:to|mt|pe|ro|df|al)-[a-f0-9-]{36}$/);assert.ok(token);
 const dir=join(root,'var/jobs',run);assert.equal(realpathSync(dir),dir);
 const record=read(join(dir,'retention.json')),lease=read(join(root,'var/qa-executor.lock.json'));
 assert.equal(record.id,run);assert.equal(record.root,root);assert.equal(record.status,'running');assert.equal(lease.run_id,run);assert.equal(lease.root,root);
 assert.equal(record.token_sha256,digest(token));assert.equal(lease.token_sha256,record.token_sha256);assert.deepEqual(record.process,lease.process);
 assert.equal(record.kind,run.slice(3,-37));assert.ok(same(processIdentity(record.process.pid),record.process));
 assert.equal(ps(process.ppid,'ppid'),record.process.pid);assert.equal(ps(process.pid,'pgid'),process.pid);
 assert.ok(record.budget&&record.budget.reserve_bytes>=20*1024**3&&record.budget.required_free_bytes-record.budget.reserve_bytes>=4*1024**3);
 let supervised=false;
 for(let i=0;i<60&&!supervised;i++){
  for(const r of record.resources??[]){const a=r.metadata?.watchdog_ready_path,b=r.metadata?.watchdog_child_path;
   if(r.kind!=='process'||r.owned!==true||typeof a!=='string'||typeof b!=='string'||dirname(resolve(a))!==dir||dirname(resolve(b))!==dir)continue;
   try{const ready=read(a),child=read(b);if(ready.schema==='curriculos/qa-command-watchdog-v1'&&child.schema===ready.schema&&ready.run_id===run&&child.run_id===run&&same(processIdentity(process.ppid),ready.process)&&same(processIdentity(process.pid),child.process)&&JSON.stringify(ready.process)===JSON.stringify(child.parent)&&JSON.stringify(ready.parent)===JSON.stringify(record.process)&&child.process_group===process.pid){supervised=true;break;}}catch{/* watchdog may still be writing receipts */}
  }
  if(!supervised)await new Promise(r=>setTimeout(r,50));
 }
 assert.ok(supervised,'Watchdog proof unavailable');
 const inputs=record.inputs;assertBarrierCodeIdentity(root,inputs.copy_source_tree_sha256,inputs.copy_dependencies_sha256,inputs.copy_node_executable,inputs.copy_node_sha256);
 const chunks:Buffer[]=[],buffer=Buffer.alloc(64*1024);let total=0;
 for(let n;(n=readSync(0,buffer,0,buffer.length,null))>0;){total+=n;assert.ok(total<=4*1024*1024,'Copy plan too large');chunks.push(Buffer.from(buffer.subarray(0,n)));}
 const raw=Buffer.concat(chunks,total);
 const files=JSON.parse(raw.toString('utf8')) as ReviewedFile[];assert.ok(Array.isArray(files)&&files.length>0&&files.length<=2000);
 if(record.kind==='reviewed-df')validateDfCopyInventory(files,run,inputs,expectedDfPlanInventory(root));
 const namespace=record.kind.replace('-','_');assert.equal(inputs[`${namespace}_materialization_plan_sha256`],digest(JSON.stringify(files)),'Copy plan differs from ledger');
 const bytes=reviewedCopyBytes(files,inputs[`${namespace}_estimated_growth_bytes`],record.budget);
 assert.equal(inputs[`${namespace}_materialization_bytes`],bytes,'Copy byte count differs from ledger');
 const workspace=join(dir,'receipt-workspace'),work=(record.resources??[]).filter((r:{kind:string;path:string})=>r.kind==='receipt-workspace'&&r.path===workspace);
 assert.equal(work.length,1);const w=work[0],s=lstatSync(workspace,{bigint:true});assert.ok(w.owned===true&&w.disposition==='retain'&&w.status==='created'&&s.isDirectory()&&!s.isSymbolicLink()&&(s.mode&0o777n)===0o700n&&(process.getuid===undefined||s.uid===BigInt(process.getuid()))&&String(s.dev)===w.metadata?.device&&String(s.ino)===w.metadata?.inode);
 const resources=(record.resources??[]).filter((r:{kind:string})=>r.kind==='reviewed-input-file');assert.equal(resources.length,files.length);
 for(let i=0;i<files.length;i++){
  const file=files[i],r=resources[i];assert.ok(r&&r.owned===true&&r.disposition==='retain'&&r.status==='planned'&&r.path===join(workspace,file.path));
  assert.deepEqual({source:r.metadata?.source,sha256:r.metadata?.sha256,bytes:r.metadata?.bytes},{source:file.path,sha256:file.sha256,bytes:file.bytes});
 }
 const proofs=files.map(file=>copyReviewedFile(root,workspace,file));
 for(let i=0;i<files.length;i++)verifyReviewedCopy(workspace,files[i],proofs[i].identity);
 assertBarrierCodeIdentity(root,inputs.copy_source_tree_sha256,inputs.copy_dependencies_sha256,inputs.copy_node_executable,inputs.copy_node_sha256);
 assert.ok(same(processIdentity(record.process.pid),record.process));
 return {schema:'curriculos/reviewed-copy-v1',run_id:run,plan_sha256:digest(JSON.stringify(files)),files:files.length,bytes};
}
main().then(value=>console.log(JSON.stringify(value))).catch(()=>{console.error('Reviewed copy failed; retain registered resources for review');process.exitCode=1;});
