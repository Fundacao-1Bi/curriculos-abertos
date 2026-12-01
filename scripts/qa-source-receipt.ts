/** Experimental executor bridge. No real-data entry point is enabled. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,lstatSync,realpathSync,openSync,readSync,closeSync,mkdirSync,readdirSync} from 'node:fs';
import {join,resolve,relative,isAbsolute,sep} from 'node:path';
import type {QaRun} from './qa-executor';

function receiptRoot(qa:QaRun,child:boolean){
 if(!child)return qa.executor.root;
 const path=join(qa.directory,'receipt-workspace');
 const rows=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===path);
 assert.equal(rows.length,1,'Exactly one child workspace must be registered');
 const row=rows[0],info=lstatSync(path,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&
  (info.mode&0o777n)===0o700n&&(process.getuid===undefined||info.uid===BigInt(process.getuid()))&&String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,
  'Child workspace identity differs from ledger');
 return path;
}

/** Reserve before allocation; this alone does not enable a child-root writer. */
export function createReceiptWorkspace(qa:QaRun){
 const path=join(qa.directory,'receipt-workspace');
 const resource=qa.registerResource({kind:'receipt-workspace',id:'receipt-workspace',path,owned:true,disposition:'retain'});
 mkdirSync(path,{mode:0o700});
 const info=lstatSync(path,{bigint:true});
 assert.ok(info.isDirectory()&&!info.isSymbolicLink()&&(info.mode&0o777n)===0o700n,'Invalid receipt workspace directory');
 qa.markResource(resource,'created',{device:String(info.dev),inode:String(info.ino)});
 return {path,resource};
}

/** Pin reviewed request and its explicitly identified cached inputs. */
export function bindSourceReceiptInputs(qa:QaRun,request:{source:string;basePublication:string;baseArtifact:string;sourceArtifact:string;cache:string;cacheChecksum:string;inputSnapshot:string},child=false){
 assert.ok(request.source&&request.basePublication);
 const root=receiptRoot(qa,child);
 const fields:Record<string,string|boolean>={receipt_source:request.source,receipt_base_publication:request.basePublication,receipt_child_workspace:child};
 if(child){
  const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline,'Child pipeline must be canonical');
  const files=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(files.length,'Child pipeline is empty');
  const contents=files.map(name=>{const path=join(pipeline,name),info=lstatSync(path);assert.ok(info.isFile()&&!info.isSymbolicLink(),'Child code must be a regular file');return `${name}:${createHash('sha256').update(readFileSync(path)).digest('hex')}\n`;}).join('');
  fields.receipt_pipeline_sha256=createHash('sha256').update(contents).digest('hex');
 }
 for(const [key,value] of Object.entries({base_artifact:request.baseArtifact,source_artifact:request.sourceArtifact,cache:request.cache,cache_checksum:request.cacheChecksum,input_snapshot:request.inputSnapshot})){
  const path=resolve(root,value),rel=relative(root,path);
  assert.ok(rel&&!rel.startsWith('..'+sep)&&rel!=='..'&&!isAbsolute(rel)&&realpathSync(path)===path&&lstatSync(path).isFile(),'Receipt input must be a regular file within the workspace');
  const digest=createHash('sha256'),fd=openSync(path,'r'),buffer=Buffer.allocUnsafe(1024*1024);
  try{for(let size;(size=readSync(fd,buffer,0,buffer.length,null))>0;)digest.update(buffer.subarray(0,size));}finally{closeSync(fd);}
  fields[`receipt_${key}`]=rel;fields[`receipt_${key}_sha256`]=digest.digest('hex');
 }
 qa.setInputs(fields);
}

/** Register fixed ingestion artifacts before starting the watchdog child. */
export function planSourceReceiptJob(qa:QaRun,child=false){
 assert.equal(qa.record.inputs.receipt_child_workspace??false,child,'Receipt input and output roots differ');
 const root=receiptRoot(qa,child),id=qa.record.id;
 const paths=['.json','-coverage.json','-samples.json','-summary.json','-coverage.md'].map(suffix=>join(root,'var/jobs',id+suffix));
 const temporaries=paths.filter(path=>path.endsWith('.json')).map(path=>path+'.tmp');
 const resources=[...paths,...temporaries].map((path,index)=>qa.registerResource({kind:'receipt-job-output',id:`receipt-job-output-${index}`,path,owned:true,disposition:'retain'}));
 qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
 return {paths,temporaries,resources};
}

/** Record exact hashes only after the child completed; failures stay planned. */
export function retainSourceReceiptJob(qa:QaRun,plan:ReturnType<typeof planSourceReceiptJob>){
 for(let i=0;i<plan.paths.length;i++){
  const path=plan.paths[i],stat=lstatSync(path);assert.ok(stat.isFile()&&!stat.isSymbolicLink(),'Receipt job output is not a regular file');
  const bytes=readFileSync(path);qa.markResource(plan.resources[i],'retained',{sha256:createHash('sha256').update(bytes).digest('hex'),bytes:bytes.length});
 }
 for(let i=0;i<plan.temporaries.length;i++){
  try{lstatSync(plan.temporaries[i]);throw Error('Receipt temporary output remains after success');}catch(error){if((error as NodeJS.ErrnoException).code!=='ENOENT')throw error;}
  qa.markResource(plan.resources[plan.paths.length+i],'retained',{observed_exists:false});
 }
}
