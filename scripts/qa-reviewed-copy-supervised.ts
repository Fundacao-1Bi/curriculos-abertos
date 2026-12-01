/** Experimental supervised copy adapter. This does not grant executor admission:
 * reviewed host-only command allowlists and real materializers remain closed. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,mkdirSync,realpathSync} from 'node:fs';
import {dirname,join} from 'node:path';
import type {QaRun} from './qa-executor';
import type {ReviewedFile} from './qa-reviewed-copy-file';
import {reviewedCopyBytes} from './qa-reviewed-copy-plan';
import {barrierDependencyHash,nodeExecutableIdentity} from './qa-runtime-code-identity';
import {sourceTreeHash} from './release-check';

const GIB=1024**3;
const sha=(s:string)=>createHash('sha256').update(s).digest('hex');
const kinds=['reviewed-to','reviewed-mt','reviewed-pe','reviewed-ro','reviewed-df','reviewed-al'] as const;

/** Register all targets before allocation. Failure leaves every target and the
 * watchdog process in the run ledger for explicit reconciliation. */
export function supervisedReviewedCopy(qa:QaRun,workspace:string,files:ReviewedFile[],estimatedGrowthBytes:number){
 const kind=qa.record.kind;assert.ok((kinds as readonly string[]).includes(kind),'Unexpected reviewed copy run');
 const root=realpathSync(qa.executor.root),expected=join(qa.directory,'receipt-workspace');
 assert.equal(workspace,expected);assert.equal(realpathSync(workspace),workspace);
 const work=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===workspace);assert.equal(work.length,1);
 const w=work[0],st=lstatSync(workspace,{bigint:true});
 assert.ok(w.owned&&w.disposition==='retain'&&w.status==='created'&&st.isDirectory()&&!st.isSymbolicLink()&&(st.mode&0o777n)===0o700n&&(process.getuid===undefined||st.uid===BigInt(process.getuid()))&&String(st.dev)===w.metadata?.device&&String(st.ino)===w.metadata?.inode,'Receipt workspace identity mismatch');
 const budget=qa.record.budget;assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,'Insufficient reviewed copy reserve');
 const bytes=reviewedCopyBytes(files,estimatedGrowthBytes,budget),plan=JSON.stringify(files),planHash=sha(plan);
 assert.ok(Buffer.byteLength(plan)<=4*1024*1024,'Copy plan too large');
 const node=nodeExecutableIdentity(),namespace=kind.replace('-','_');
 qa.setInputs({copy_source_tree_sha256:sourceTreeHash(root),copy_dependencies_sha256:barrierDependencyHash(root),copy_node_executable:node.path,copy_node_sha256:node.sha256,[`${namespace}_materialization_plan_sha256`]:planHash,[`${namespace}_materialization_bytes`]:bytes,[`${namespace}_estimated_growth_bytes`]:estimatedGrowthBytes});
 const dirs=new Set<string>();for(const file of files){let dir=dirname(file.path);while(dir!=='.'){dirs.add(dir);dir=dirname(dir);}}
 const ordered=[...dirs].sort((a,b)=>a.split('/').length-b.split('/').length||a.localeCompare(b));
 const dirResources=ordered.map((name,i)=>({name,id:qa.registerResource({kind:'reviewed-input-directory',id:`reviewed-input-directory-${i}`,path:join(workspace,name),owned:true,disposition:'retain'})}));
 const fileResources=files.map((file,i)=>({file,id:qa.registerResource({kind:'reviewed-input-file',id:`reviewed-input-file-${i}`,path:join(workspace,file.path),owned:true,disposition:'retain',metadata:{source:file.path,sha256:file.sha256,bytes:file.bytes}})}));
 for(const row of dirResources){qa.checkpoint();const path=join(workspace,row.name);assert.equal(realpathSync(dirname(path)),dirname(path));mkdirSync(path,{mode:0o700});qa.markResource(row.id,'retained');}
 const lease=qa.childEnvironment();
 const output=String(qa.commandSync(node.path,['--import','tsx',join(root,'scripts/qa-reviewed-copy-child.ts')],{timeout:30*60*1000,input:plan,isolatedEnvironment:true,env:{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',HOME:process.env.HOME,QA_EXECUTOR_ROOT:lease.QA_EXECUTOR_ROOT,QA_EXECUTOR_RUN_ID:lease.QA_EXECUTOR_RUN_ID,QA_EXECUTOR_TOKEN:lease.QA_EXECUTOR_TOKEN}}));
 let result:unknown;try{result=JSON.parse(output);}catch{throw Error('Supervised copy returned an invalid receipt');}
 assert.deepEqual(result,{schema:'curriculos/reviewed-copy-v1',run_id:qa.record.id,plan_sha256:planHash,files:files.length,bytes},'Supervised copy receipt mismatch');
 qa.throwIfAborted();for(const row of fileResources)qa.markResource(row.id,'retained',{copied_bytes:row.file.bytes});
 return {files:files.length,bytes,plan_sha256:planHash,estimated_growth_bytes:estimatedGrowthBytes};
}
