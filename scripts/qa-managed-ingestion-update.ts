/** Experimental private QA integration; no CLI and no publication/default change. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {existsSync,lstatSync,mkdirSync,readFileSync,realpathSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {pool} from '../src/db/client';
import {prepareGlobalIngestionUpdate,type GlobalIngestionInput,type ManagedGlobalIngestion} from '../src/domain/ingestion-update';
import type {ShardedArtifactResult} from '../src/domain/shard-writer';
import {currentQaRun,type DockerContainer,type QaRun} from './qa-executor';
import {qaShardLifecycle} from './qa-shard-lifecycle';

const digest=(data:string|Buffer)=>createHash('sha256').update(data).digest('hex');
function absent(path:string){try{lstatSync(path);return false;}catch(error){if((error as NodeJS.ErrnoException).code==='ENOENT')return true;throw error;}}
/** The host-side writer and both QA services must see the same bundle tree. */
export function assertManagedQaOutputMount(containers:DockerContainer[],project:string,outputRoot:string){
 const expected=realpathSync(outputRoot);
 for(const service of ['app','worker']){
  const rows=containers.filter(container=>container.State.Running&&container.Config.Labels?.['com.docker.compose.project']===project&&container.Config.Labels?.['com.docker.compose.service']===service);
  assert.equal(rows.length,1,`QA ${service} is not uniquely identified`);
  const mounts=rows[0].Mounts.filter(mount=>mount.Type==='bind'&&mount.Destination==='/app/data/bundles');
  assert.equal(mounts.length,1,`QA ${service} has no unique bundle bind`);
  assert.equal(realpathSync(mounts[0].Source.replace(/^\/host_mnt(?=\/)/,'')),expected,`QA ${service} bundle bind differs from host output root`);
  if(service==='worker')assert.equal(mounts[0].RW,true,'QA worker bundle bind is read-only');
 }
}
/** Create hooks only for a live executor context. They retain partial files on failure. */
export function qaManagedIngestionHooks(qa:QaRun,outputRoot:string,baselineDefault:string):ManagedGlobalIngestion {
 assert.equal(currentQaRun(),qa,'Managed ingestion requires the active QA executor');
 assert.ok(qa.record.kind==='managed-ingestion','Managed ingestion requires its dedicated QA run kind');
 assert.ok(qa.record.inputs.database==='curriculos_qa'&&typeof qa.record.inputs.project==='string','QA database must be verified before creating hooks');
 const lifecycle=qaShardLifecycle(qa,outputRoot);let reportId='',tempId='',importId='';
 const register=(kind:string,path:string,entryKind:'file'|'directory')=>{
  const id=`${kind}-${digest(path)}`;qa.registerResource({kind,id,path,owned:true,disposition:'retain',metadata:{entry_kind:entryKind}});return id;
 };
 return {
  lifecycle,
  beforeCoverageReport(root,report,temporary){
   assert.equal(root,resolve('var/ingestion-revalidation'));assert.equal(temporary,report+'.tmp');
   if(!existsSync(root)){const id=register('managed-coverage-directory',root,'directory');mkdirSync(root,{mode:0o700});const stat=lstatSync(root,{bigint:true});assert.ok(stat.isDirectory()&&!stat.isSymbolicLink());qa.markResource(id,'retained',{device:String(stat.dev),inode:String(stat.ino)});}
   else{const stat=lstatSync(root);assert.ok(stat.isDirectory()&&!stat.isSymbolicLink(),'Coverage output root is not a real directory');}
   assert.ok(absent(report)&&absent(temporary),'Coverage output already exists');
   reportId=register('managed-coverage-output',report,'file');tempId=register('managed-coverage-temporary',temporary,'file');
  },
  runCoverageReport(python,args,timeout){
   assert.ok(args.length>=1&&args[0]==='pipeline/release_check.py','Unexpected coverage checker');
   const script=[
    'import contextlib,json,os,runpy,sys',
    'from pathlib import Path',
    'sys.path.insert(0,str(Path(sys.argv[1]).resolve().parent))',
    'sys.argv=sys.argv[1:]',
    'code=0',
    'with open(os.devnull,"w") as sink, contextlib.redirect_stdout(sink):',
    ' try: runpy.run_path(sys.argv[0],run_name="__main__")',
    ' except SystemExit as error: code=error.code',
    'if type(code) is not int or code not in (0,1): raise RuntimeError("coverage checker failed")',
    'print(json.dumps({"exit_code":code}))',
   ].join('\n');
   const value=qa.commandSync(python,['-B','-c',script,...args],{timeout,env:{CURRICULOS_QA_EXCLUSIVE_OUTPUT:'1'}});
   assert.equal(typeof value,'string');const parsed=JSON.parse(value as string) as {exit_code?:unknown};assert.ok(parsed.exit_code===0||parsed.exit_code===1,'Invalid coverage checker result');return parsed.exit_code;
  },
  afterCoverageReport(report,temporary,sha256,bytes){
   assert.ok(reportId&&tempId&&absent(temporary),'Coverage temporary not closed');
   const stat=lstatSync(report);assert.ok(stat.isFile()&&!stat.isSymbolicLink()&&stat.size===bytes);assert.equal(digest(readFileSync(report)),sha256);
   qa.markResource(reportId,'retained',{sha256,bytes});qa.markResource(tempId,'retained',{observed_absent:true});
  },
  async validateArtifact(result:ShardedArtifactResult,logicalBundlePaths=false){
   const root=qa.executor.root,python=join(root,'var/venv-pipeline/bin/python');
   const script='import json,sys;from pathlib import Path;sys.path.insert(0,str(Path(sys.argv[1])/"pipeline"));from validate_artifact import validate_artifact;print(json.dumps(validate_artifact(Path(sys.argv[1]),Path(sys.argv[2]),logical_bundle_root=Path(sys.argv[3]) if len(sys.argv)>3 else None)))';
   const value=qa.commandSync(python,['-B','-c',script,root,result.filename,...(logicalBundlePaths?[result.root]:[])],{timeout:30*60*1000});
   assert.equal(typeof value,'string');return JSON.parse(value as string) as {publication:string;artifact_sha256:string;status:string};
  },
  async beforeImport(result){
   const existing=await pool.query('SELECT id FROM publications WHERE id=$1',[result.manifest.id]);assert.equal(existing.rowCount,0,'Managed candidate already exists; explicit adjudication required');
   importId=`managed-candidate-import-${digest(result.manifest.id)}`;
   // The preceding absence read cannot establish authorship across a race.
   // Keep the intent non-owned until the import transaction proves insertion.
   qa.registerResource({kind:'managed-candidate-import',id:importId,project:String(qa.record.inputs.project),owned:false,disposition:'retain',metadata:{publication:result.manifest.id,artifact_sha256:result.sha256,default_before:baselineDefault}});
  },
  async afterPreservation(result,receipt,proof){
   assert.ok(importId&&receipt.id===result.manifest.id,'Managed candidate import identity differs');
   assert.equal(receipt.already_imported,false,'Concurrent candidate import requires explicit adjudication');
   const current=(await pool.query('SELECT publication_id FROM current_publication WHERE singleton=true')).rows[0]?.publication_id;assert.equal(current,baselineDefault,'QA default changed during private import');
   const report=JSON.stringify({publication:receipt.id,artifact_sha256:result.sha256,default_before:baselineDefault,default_after:current,proof});
   qa.recordReport('managed-ingestion-preservation',JSON.parse(report));qa.markResource(importId,'retained',{artifact_sha256:result.sha256,default_after:current,preservation_sha256:digest(report),inserted_by_transaction:true});
  },
  finalize(result){lifecycle.finalize(result);},
 };
}

/** QA verification and admission precede any input/output allocation. */
export async function prepareManagedQaIngestion(qa:QaRun,input:GlobalIngestionInput,project:string,baseUrl:string){
 assert.equal(currentQaRun(),qa,'Managed ingestion requires the active QA executor');
 assert.equal(qa.record.kind,'managed-ingestion');assert.equal(input.managed,undefined,'Caller cannot replace managed hooks');
 assert.equal(realpathSync(process.cwd()),qa.executor.root,'Managed ingestion must run from the canonical QA workspace');
 qa.checkpoint();
 assert.equal(qa.record.inputs.reviewed_base_publication,input.base_publication,'Base was not fixed at admission');
 assert.equal(qa.record.inputs.reviewed_base_artifact_sha256,input.base_artifact_sha256,'Base artifact was not fixed at admission');
 assert.equal(qa.record.inputs.reviewed_raw_artifact_sha256,input.raw_artifact_sha256,'Source receipt was not fixed at admission');
 assert.equal(qa.record.inputs.reviewed_target_source_ids,JSON.stringify([...input.target_source_ids].sort()),'Target sources were not fixed at admission');
 assert.equal(resolve(input.output_directory),resolve('data/bundles',`managed-${qa.record.id}`),'Candidate output must use the private run directory');
 assertManagedQaOutputMount(qa.executor.probes.containers(),project,resolve('data/bundles'));
 // A live, durable and independently recoverable QA write barrier is still
 // required; merely observing zero jobs is not a barrier. Fail before SQL or
 // any candidate allocation until that adapter exists and has been verified.
 throw new Error('Managed QA ingestion is disabled until durable quiescence and recovery are implemented');
 /* c8 ignore start -- deliberately unreachable until the barrier adapter exists */
 const query=async(sql:string)=>{const result=await pool.query(sql);return {rows:result.rows as Record<string,unknown>[]};};
 await qa.assertQaDatabase(query,project,baseUrl);await qa.assertPublicationLimit(query,1);
 const baseline=(await pool.query('SELECT publication_id FROM current_publication WHERE singleton=true')).rows[0]?.publication_id;assert.ok(typeof baseline==='string'&&baseline);
 qa.setInputs({managed_base_publication:input.base_publication,managed_base_artifact_sha256:input.base_artifact_sha256,managed_raw_artifact_sha256:input.raw_artifact_sha256,managed_default_before:baseline});
 const managed=qaManagedIngestionHooks(qa,resolve('data/bundles'),baseline);
 return prepareGlobalIngestionUpdate({...input,managed,signal:qa.signal});
 /* c8 ignore stop */
}
