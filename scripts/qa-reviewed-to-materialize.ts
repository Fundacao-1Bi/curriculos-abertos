/** Materialize reviewed TO inputs only inside a registered QaExecutor child.
 * No CLI and no national run is initiated by this module.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {constants,closeSync,fstatSync,fsyncSync,lstatSync,mkdirSync,openSync,readSync,readdirSync,realpathSync,writeSync} from 'node:fs';
import {dirname,isAbsolute,join,relative,resolve,sep} from 'node:path';
import type {QaRun} from './qa-executor';

const GIB=1024**3;
const BASE='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json';
const FIXED:Record<string,string>={
 [BASE]:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
 'var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json':'97db4be22c1a8d61c966df11a2dea4b0a19e3a3a9a22bf0dee7b804776e3b512',
 'docs/evidence/source-audit-to/progressive-core-20261105/soft-hyphen-delta-candidate.json':'0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732',
 'var/jobs/to-ei-position-binding-20261105/unbound-sample-drafts-with-position.json':'e640390190b627ba9bd48396680774062d6739db7f8b669d4f415f0901cdae18',
};
const DRAFT='var/jobs/to-ei-position-binding-20261105/unbound-sample-drafts-with-position.json';
const sha=(v:Buffer|string)=>createHash('sha256').update(v).digest('hex');
export type ReviewedCopy = {path:string;sha256:string;bytes:number};
export function copyCheckpointDue(count:number,next:number){return count>=next;}

function safeRelative(root:string,name:string):string {
 assert.ok(name && !isAbsolute(name) && !name.split('/').some(x=>!x||x==='.'||x==='..'),'Invalid input path');
 const p=resolve(root,name),rel=relative(root,p);
 assert.ok(rel && rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(p)===p,'Input must be canonical inside workspace');
 const s=lstatSync(p);assert.ok(s.isFile()&&!s.isSymbolicLink(),'Input must be a regular file');return p;
}
const sameFile=(a:ReturnType<typeof statProof>,b:ReturnType<typeof statProof>)=>a.dev===b.dev&&a.ino===b.ino&&a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs;
function statProof(path:string){return lstatSync(path,{bigint:true});}
/** Open before trusting file type; O_NONBLOCK prevents a swapped FIFO from
 * blocking the executor between path inspection and open. Caller owns the fd. */
export function openReviewedRegularFile(path:string,expectedBytes?:number){
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{const before=fstatSync(fd,{bigint:true}),current=statProof(path);
  assert.ok(before.isFile()&&!current.isSymbolicLink()&&sameFile(before,current),'Reviewed input is not the same regular file');
  assert.ok(before.size<=BigInt(Number.MAX_SAFE_INTEGER)&&(expectedBytes===undefined||before.size===BigInt(expectedBytes)),'Reviewed input size mismatch');
  return {fd,before};
 }catch(error){closeSync(fd);throw error;}
}
function assertReviewedFileUnchanged(path:string,fd:number,before:ReturnType<typeof statProof>){
 const after=fstatSync(fd,{bigint:true}),current=statProof(path);
 assert.ok(after.isFile()&&!current.isSymbolicLink()&&sameFile(before,after)&&sameFile(after,current),'Reviewed input changed during read');
}
function hashFile(path:string):string {
 const hash=createHash('sha256'),{fd,before}=openReviewedRegularFile(path),buf=Buffer.allocUnsafe(1024*1024);let count=0;
 try{for(let n;(n=readSync(fd,buf,0,buf.length,null))>0;){count+=n;assert.ok(BigInt(count)<=before.size,'Reviewed input grew during read');hash.update(buf.subarray(0,n));}
  assert.equal(BigInt(count),before.size,'Reviewed input truncated during read');assertReviewedFileUnchanged(path,fd,before);
 }finally{closeSync(fd);}return hash.digest('hex');
}

/** A control object must be parsed from the same bytes whose pin was checked. */
export function readReviewedControl(path:string,expected:string):Buffer{
 assert.match(expected,/^[a-f0-9]{64}$/);const {fd,before}=openReviewedRegularFile(path);
 try{assert.ok(before.size<=64n*1024n*1024n,'Reviewed control exceeds bound');const value=Buffer.alloc(Number(before.size));let count=0;
  while(count<value.length){const n=readSync(fd,value,count,value.length-count,null);assert.ok(n>0,'Reviewed control truncated');count+=n;}
  const extra=Buffer.alloc(1);assert.equal(readSync(fd,extra,0,1,null),0,'Reviewed control grew');assertReviewedFileUnchanged(path,fd,before);
  assert.equal(sha(value),expected,'Reviewed control hash mismatch');return value;
 }finally{closeSync(fd);}
}

/** Build the immutable inventory from the reviewed manifesto and attestations.
 * `reviewedPipelineSha256` must be supplied from a separately reviewed identity.
 */
export function reviewedToInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/);
 const entries=new Map<string,ReviewedCopy>();
 function add(name:unknown,expected:unknown,expectedBytes?:unknown){
  assert.ok(typeof name==='string'&&typeof expected==='string'&&/^[a-f0-9]{64}$/.test(expected),'Invalid input pin');
  const path=safeRelative(root,name),stat=lstatSync(path);assert.ok(Number.isSafeInteger(stat.size));
  if(expectedBytes!==undefined)assert.equal(stat.size,expectedBytes,'Input size mismatch');
  assert.equal(hashFile(path),expected,`Input hash mismatch: ${name}`);
  const old=entries.get(name);assert.ok(!old||(old.sha256===expected&&old.bytes===stat.size),'Conflicting input pin');
  entries.set(name,{path:name,sha256:expected,bytes:stat.size});
 }
 for(const [name,digest] of Object.entries(FIXED))add(name,digest);
 const base=JSON.parse(readReviewedControl(safeRelative(root,BASE),FIXED[BASE]).toString('utf8')) as {format?:string;parts?:Array<{kind?:string;path?:string;decoded_bytes?:number;sha256?:string;bytes?:number}>;schema_path?:string;schema_sha256?:string;sources?:Array<Record<string,unknown>>};
 assert.equal(base.format,'curriculos-abertos/sharded-v1');assert.ok(Array.isArray(base.parts)&&base.parts.length>0);
 let decodedBytes=0;
 for(const part of base.parts){
  assert.ok(part && typeof part.kind==='string'&&['items','relations'].includes(part.kind)&&typeof part.path==='string'&&part.path.startsWith('data/bundles/'));
  assert.ok(typeof part.decoded_bytes==='number'&&Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0);
  decodedBytes+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decodedBytes));add(part.path,part.sha256,part.bytes);
 }
 add(base.schema_path,base.schema_sha256);
 assert.ok(Array.isArray(base.sources));const source=base.sources.filter(x=>x.id==='to-dct-ei');assert.equal(source.length,1);
 add(source[0].local_path,source[0].sha256);
 const draft=JSON.parse(readReviewedControl(safeRelative(root,DRAFT),FIXED[DRAFT]).toString('utf8')) as {samples?:Array<Record<string,unknown>>};assert.ok(Array.isArray(draft.samples)&&draft.samples.length>0);
 function collect(value:unknown):void{
  if(Array.isArray(value)){value.forEach(collect);return;}
  if(!value||typeof value!=='object')return;
  const v=value as Record<string,unknown>;
  if('path' in v||'sha256' in v){assert.deepEqual(Object.keys(v).sort(),['path','sha256']);add(v.path,v.sha256);return;}
  Object.values(v).forEach(collect);
 }
 for(const sample of draft.samples){assert.ok(sample.position_attestation);collect(sample.position_attestation);if(sample.typographic_equivalence)collect(sample.typographic_equivalence);}
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const names=readdirSync(pipeline).filter(x=>x.endsWith('.py')).sort();assert.ok(names.length>0);
 const lines:string[]=[];
 for(const name of names){const rel=`pipeline/${name}`,path=safeRelative(root,rel),digest=hashFile(path);add(rel,digest);lines.push(`${name}:${digest}\n`);}
 assert.equal(sha(lines.join('')),reviewedPipelineSha256,'Pipeline differs from separately reviewed identity');
 const files=[...entries.values()].sort((a,b)=>a.path<b.path?-1:a.path>b.path?1:0);
 const copiedBytes=files.reduce((n,x)=>n+x.bytes,0);assert.ok(Number.isSafeInteger(copiedBytes));
 // Two decoded corpus equivalents + input copies + 1 GiB margin; at least the
 // bridge's existing 4 GiB guard. This is planning, not measured peak usage.
 const estimatedGrowthBytes=Math.max(4*GIB,copiedBytes+2*decodedBytes+GIB);
 assert.ok(Number.isSafeInteger(estimatedGrowthBytes));
 return {files,copiedBytes,decodedBytes,estimatedGrowthBytes,reviewedPipelineSha256};
}

/** Pre-register every path before creating any input. Only retained resources
 * are created. Failed/partial copies remain in the ledger for reconciliation.
 */
export function materializeReviewedInputs(qa:QaRun,child:string,files:ReviewedCopy[],estimatedGrowthBytes:number,namespace:'reviewed_to'|'reviewed_ms'|'reviewed_mt'|'reviewed_pe'|'reviewed_ro'|'reviewed_df'='reviewed_to'){
 const root=realpathSync(qa.executor.root),expected=join(qa.directory,'receipt-workspace');
 assert.equal(child,expected);assert.equal(realpathSync(child),child);
 const workspace=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(workspace.length,1);const w=workspace[0],st=lstatSync(child,{bigint:true});
 assert.ok(w.owned&&w.disposition==='retain'&&w.status==='created'&&st.isDirectory()&&!st.isSymbolicLink()&&
  (st.mode&0o777n)===0o700n&&(process.getuid===undefined||st.uid===BigInt(process.getuid()))&&
  String(st.dev)===w.metadata?.device&&String(st.ino)===w.metadata?.inode,'Child workspace identity mismatch');
 const budget=qa.record.budget;assert.ok(budget&&(budget.reserve_bytes??0)>=20*GIB&&
  budget.required_free_bytes-(budget.reserve_bytes??0)>=Math.max(4*GIB,estimatedGrowthBytes),'Insufficient reviewed TO budget');
 assert.ok(Array.isArray(files)&&files.length>0&&Number.isSafeInteger(estimatedGrowthBytes));
 const unique=new Set<string>(),dirs=new Set<string>();
 for(const item of files){
  assert.ok(item&&typeof item.path==='string'&&/^[a-f0-9]{64}$/.test(item.sha256)&&Number.isSafeInteger(item.bytes)&&item.bytes>=0);
  safeRelative(root,item.path);assert.ok(!unique.has(item.path),'Duplicate planned input');unique.add(item.path);
  let dir=dirname(item.path);while(dir!=='.'){dirs.add(dir);dir=dirname(dir);}
 }
 const orderedDirs=[...dirs].sort((a,b)=>a.split('/').length-b.split('/').length||a.localeCompare(b));
 const dirResources=orderedDirs.map((name,i)=>({name,id:qa.registerResource({kind:'reviewed-input-directory',id:`reviewed-input-directory-${i}`,path:join(child,name),owned:true,disposition:'retain'})}));
 const fileResources=files.map((item,i)=>({item,id:qa.registerResource({kind:'reviewed-input-file',id:`reviewed-input-file-${i}`,path:join(child,item.path),owned:true,disposition:'retain',metadata:{source:item.path,sha256:item.sha256,bytes:item.bytes}})}));
 qa.setInputs({[`${namespace}_materialization_plan_sha256`]:sha(JSON.stringify(files)),[`${namespace}_materialization_bytes`]:files.reduce((n,x)=>n+x.bytes,0),[`${namespace}_estimated_growth_bytes`]:estimatedGrowthBytes});
 for(const row of dirResources){qa.checkpoint();mkdirSync(join(child,row.name),{mode:0o700});qa.markResource(row.id,'retained');}
 const buf=Buffer.allocUnsafe(1024*1024);
 for(const row of fileResources){
  qa.checkpoint();const src=safeRelative(root,row.item.path),dst=join(child,row.item.path);
  const {fd:from,before}=openReviewedRegularFile(src,row.item.bytes);
  let to:number;
  try{to=openSync(dst,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);}
  catch(error){closeSync(from);throw error;}
  let count=0,nextCheckpoint=16*1024*1024;const digest=createHash('sha256');
  try{qa.markResource(row.id,'created');for(let n;(n=readSync(from,buf,0,buf.length,null))>0;){count+=n;assert.ok(count<=row.item.bytes,'Input grew during copy');digest.update(buf.subarray(0,n));let written=0;while(written<n)written+=writeSync(to,buf,written,n-written);if(copyCheckpointDue(count,nextCheckpoint)){qa.checkpoint();nextCheckpoint=count+16*1024*1024;}}assertReviewedFileUnchanged(src,from,before);fsyncSync(to);}
  finally{closeSync(from);closeSync(to);}
  assert.equal(count,row.item.bytes,'Input changed during copy');assert.equal(digest.digest('hex'),row.item.sha256,'Input changed during copy');
  assert.equal(hashFile(dst),row.item.sha256,'Copied input mismatch');qa.markResource(row.id,'retained',{copied_bytes:count});
 }
 return {files:files.length,bytes:files.reduce((n,x)=>n+x.bytes,0),plan_sha256:sha(JSON.stringify(files))};
}

export function materializeReviewedTo(qa:QaRun,child:string,reviewedPipelineSha256:string){
 const plan=reviewedToInputPlan(qa.executor.root,reviewedPipelineSha256);
 const result=materializeReviewedInputs(qa,child,plan.files,plan.estimatedGrowthBytes);
 return {...result,estimated_growth_bytes:plan.estimatedGrowthBytes,decoded_bytes:plan.decodedBytes};
}
