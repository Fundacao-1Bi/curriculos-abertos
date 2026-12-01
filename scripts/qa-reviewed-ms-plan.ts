/** Read-only inventory for the reviewed MS EI receipt. No run or copy is started.
 *
 * The caller must review the pipeline identity separately, acquire QaExecutor's
 * lease, reserve this plan's growth and use materializeReviewedInputs. A plan
 * is neither a receipt nor proof of documentary acceptance.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {constants,closeSync,fstatSync,lstatSync,openSync,readSync,readdirSync,realpathSync} from 'node:fs';
import {isAbsolute,join,relative,resolve,sep} from 'node:path';
import {materializeReviewedInputs,type ReviewedCopy} from './qa-reviewed-to-materialize';
import type {QaRun} from './qa-executor';

const GIB=1024**3;
export const MS_BASE='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json';
export const MS_DELTA='docs/evidence/source-audit-ms-ei/progressive-20261105/position-delta-proposal.json';
export const MS_BINDING='docs/evidence/source-audit-ms-ei/progressive-20261105/eca-census-sample-binding-v2.json';
export const MS_FIXED:Readonly<Record<string,string>>={
 [MS_BASE]:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',
 [MS_DELTA]:'95743df01cf3cda163157772a14c8a47d2498511e6a879cbc92514aafbfb6091',
 [MS_BINDING]:'f017d4f7265582e40d1f6ea4dd1b4adcbb63c2559725afdc2cabd7283ec7dbc6',
 'docs/evidence/source-audit-ms-ei/progressive-20261105/independent-binding-review.md':'158af6ff91822badf8307b9e094c816e5487716643112ee6136c28cdbc97942d',
 'docs/evidence/source-audit-ms-ei/progressive-20261105/independent-position-delta-review.md':'654cfe2e5d2afd7a8bab980f665db797e214a8e862d7fa02445480b8a2d67d38',
 'docs/evidence/source-audit-ms-ei/progressive-20261105/independent-sample-preservation-review.md':'9ece73d1fbcf597cf8a2bd8fce456aaef9d56b8ecea02ae45f5eb573cc2166e1',
 'docs/evidence/source-audit-ms-ei/progressive-20261105/independent-position-applicator-review.md':'88d1352156e3c9395d7d7611a2aba41c04c27bbec096c67aaa70aecd148f2c18',
 'docs/evidence/source-audit-ms-ei/progressive-20261105/independent-receipt-producer-review.md':'a83ea06b0e8ee338de1d31b282e358f29377d26f4e6fc288a434dd922d321297',
 'docs/evidence/source-audit-ms-ei/progressive-20261105/independent-receipt-scope-review.md':'a412a628de923be41ecc93fcdcb7d67ce0bab44b1739b3b41ec5c0d178fbe302',
};
const FIXED=MS_FIXED;
const SOURCE='ms-cr-eief-v110', PUBLICATION='ca-update-eca79f490623fc39addc954989d5e83f';
const PDF='176d738032cba747e02e1ce2c73bb1a7e8d2d0e1d7f875340a2215e599e37271';
type Pin={path:string;sha256:string};
type Binding={source_id:string;publication:string;inputs:Record<string,Pin>;script_sha256:string};
type Delta={source_id:string;publication:string;manifest_sha256:string;binding_sha256:string;pdf_sha256:string;adapter_sha256:string;script_sha256:string};
type Manifest={id:string;format:string;schema_path:string;schema_sha256:string;sources:Array<{id:string;sha256:string;local_path:string}>;parts:Array<{kind:string;path:string;sha256:string;bytes:number;decoded_bytes:number}>};
const sha=(value:Buffer|string)=>createHash('sha256').update(value).digest('hex');
const hex=(value:unknown):value is string=>typeof value==='string'&&/^[0-9a-f]{64}$/.test(value);

/** Extract explicit documentary dependencies only after the caller authenticates
 * the binding and delta bytes. Strictly bind the PDF and the producer scripts. */
export function msDocumentaryPins(binding:Binding,delta:Delta):Array<[string,string]>{
 assert.equal(binding.source_id,SOURCE);assert.equal(binding.publication,PUBLICATION);
 assert.equal(delta.source_id,SOURCE);assert.equal(delta.publication,PUBLICATION);
 assert.equal(delta.manifest_sha256,FIXED[MS_BASE]);assert.equal(delta.binding_sha256,FIXED[MS_BINDING]);
 assert.equal(delta.pdf_sha256,PDF);assert.equal(binding.inputs?.bundle?.path,MS_BASE);
 assert.equal(binding.inputs?.bundle?.sha256,FIXED[MS_BASE]);assert.equal(binding.inputs?.pdf?.sha256,PDF);
 const entries=new Map<string,string>();
 function add(path:unknown,digest:unknown){
  assert.ok(typeof path==='string'&&path.length>0&&!isAbsolute(path)&&!path.split('/').some(x=>!x||x==='.'||x==='..')&&hex(digest),'Invalid documentary pin');
  assert.ok(!entries.has(path)||entries.get(path)===digest,'Conflicting documentary pin');entries.set(path,digest);
 }
 const expected=['bundle','pdf','adapter','census','tables','history','peer'];
 assert.deepEqual(Object.keys(binding.inputs??{}).sort(),expected.sort(),'Documentary input inventory changed');
 for(const name of expected){const value=binding.inputs[name];assert.ok(value&&typeof value==='object');add(value.path,value.sha256);}
 assert.equal(binding.inputs.adapter.sha256,delta.adapter_sha256);
 add('docs/evidence/source-audit-ms-ei/progressive-20261105/bind_ms_ei.py',binding.script_sha256);
 add('docs/evidence/source-audit-ms-ei/progressive-20261105/prepare_position_delta.py',delta.script_sha256);
 return [...entries].sort(([a],[b])=>a<b?-1:a>b?1:0);
}

function safeFile(root:string,name:string){
 assert.ok(name&&!isAbsolute(name)&&!name.split('/').some(x=>!x||x==='.'||x==='..'),'Invalid input path');
 const path=resolve(root,name),rel=relative(root,path);
 assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep)&&realpathSync(path)===path,'Input is outside workspace or symlinked');
 const info=lstatSync(path);assert.ok(info.isFile()&&!info.isSymbolicLink()&&Number.isSafeInteger(info.size));return {path,bytes:info.size};
}
/** Hash a regular file through a nonblocking descriptor. A FIFO substituted
 * after path inspection must fail instead of blocking the executor parent. */
export function hashMsPlanFile(path:string,expectedBytes:number){
 assert.ok(Number.isSafeInteger(expectedBytes)&&expectedBytes>=0,'Invalid expected input size');
 const pathBefore=lstatSync(path,{bigint:true});assert.ok(pathBefore.isFile()&&!pathBefore.isSymbolicLink(),'Input must be regular');
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true});
  const same=(a:typeof before,b:typeof before)=>a.dev===b.dev&&a.ino===b.ino&&a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs;
  assert.ok(before.isFile()&&same(before,pathBefore)&&before.size===BigInt(expectedBytes),'Input identity or size changed');
  const hash=createHash('sha256'),buf=Buffer.allocUnsafe(1024*1024);let total=0;
  for(let n;(n=readSync(fd,buf,0,buf.length,null))>0;){total+=n;assert.ok(total<=expectedBytes,'Input grew during hashing');hash.update(buf.subarray(0,n));}
  const after=fstatSync(fd,{bigint:true}),atPath=lstatSync(path,{bigint:true});
  assert.ok(total===expectedBytes&&after.isFile()&&!atPath.isSymbolicLink()&&same(before,after)&&same(before,atPath),'Input changed during hashing');
  return hash.digest('hex');
 }finally{closeSync(fd);}
}

/** Read the exact bytes that are authenticated and subsequently parsed. */
export function readMsPlanControl(path:string,expectedBytes:number,expectedSha256:string):Buffer{
 assert.ok(Number.isSafeInteger(expectedBytes)&&expectedBytes>=0&&expectedBytes<=64*1024**2&&hex(expectedSha256),'Invalid control pin or size');
 const pathBefore=lstatSync(path,{bigint:true});assert.ok(pathBefore.isFile()&&!pathBefore.isSymbolicLink(),'Control must be regular');
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true});
  const same=(a:typeof before,b:typeof before)=>a.dev===b.dev&&a.ino===b.ino&&a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs;
  assert.ok(before.isFile()&&same(before,pathBefore)&&before.size===BigInt(expectedBytes),'Control identity or size changed');
  const bytes=Buffer.alloc(expectedBytes);let position=0;
  while(position<bytes.length){const n=readSync(fd,bytes,position,bytes.length-position,null);assert.ok(n>0,'Control truncated during reading');position+=n;}
  const extra=Buffer.alloc(1);assert.equal(readSync(fd,extra,0,1,null),0,'Control grew during reading');
  const after=fstatSync(fd,{bigint:true}),atPath=lstatSync(path,{bigint:true});
  assert.ok(after.isFile()&&!atPath.isSymbolicLink()&&same(before,after)&&same(before,atPath),'Control changed during reading');
  assert.equal(sha(bytes),expectedSha256,'Control hash mismatch');return bytes;
 }finally{closeSync(fd);}
}

/** Collect and hash a supplied inventory. It does not authenticate that the
 * supplied manifest or pins are reviewed; only reviewedMsInputPlan does that. */
export function collectMsPlanFiles(root:string,base:Manifest,pins:Array<[string,string]>,reviewedPipelineSha256:string){
 root=realpathSync(root);assert.ok(hex(reviewedPipelineSha256),'Reviewed pipeline identity required');
 const entries=new Map<string,ReviewedCopy>();
 function add(name:unknown,digest:unknown,expectedBytes?:unknown){
  assert.ok(typeof name==='string'&&hex(digest),'Invalid input pin');const info=safeFile(root,name);
  if(expectedBytes!==undefined)assert.equal(info.bytes,expectedBytes,'Input size mismatch');
  assert.equal(hashMsPlanFile(info.path,info.bytes),digest,`Input hash mismatch: ${name}`);
  const old=entries.get(name);assert.ok(!old||(old.sha256===digest&&old.bytes===info.bytes),'Conflicting input pin');
  entries.set(name,{path:name,sha256:digest,bytes:info.bytes});
 }
 for(const [name,digest] of pins)add(name,digest);
 assert.ok(Array.isArray(base.parts)&&base.parts.length>0);let decodedBytes=0;
 for(const part of base.parts){
  assert.ok(part&&['items','relations'].includes(part.kind)&&typeof part.path==='string'&&part.path.startsWith('data/bundles/'));
  assert.ok(Number.isSafeInteger(part.decoded_bytes)&&part.decoded_bytes>=0);decodedBytes+=part.decoded_bytes;assert.ok(Number.isSafeInteger(decodedBytes));
  add(part.path,part.sha256,part.bytes);
 }
 add(base.schema_path,base.schema_sha256);
 const pipeline=join(root,'pipeline');assert.equal(realpathSync(pipeline),pipeline);
 const names=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(names.length>0);const lines:string[]=[];
 for(const name of names){const rel=`pipeline/${name}`,info=safeFile(root,rel),digest=hashMsPlanFile(info.path,info.bytes);add(rel,digest);lines.push(`${name}:${digest}\n`);}
 assert.equal(sha(lines.join('')),reviewedPipelineSha256,'Pipeline differs from reviewed identity');
 const files=[...entries.values()].sort((a,b)=>a.path<b.path?-1:a.path>b.path?1:0);
 const copiedBytes=files.reduce((sum,row)=>sum+row.bytes,0);assert.ok(Number.isSafeInteger(copiedBytes));
 const estimatedGrowthBytes=Math.max(4*GIB,copiedBytes+2*decodedBytes+GIB);assert.ok(Number.isSafeInteger(estimatedGrowthBytes));
 return {source:SOURCE,base:PUBLICATION,files,copiedBytes,decodedBytes,estimatedGrowthBytes,reviewedPipelineSha256};
}

/** Hashes all input bytes, including shards. This is a national read and must
 * be coordinated, budgeted and registered before invocation. */
export function reviewedMsInputPlan(root:string,reviewedPipelineSha256:string){
 root=realpathSync(root);
 // Authenticate before parsing; never derive the pins from an unverified file.
 const controls=new Map<string,Buffer>();const parsed=new Set([MS_BASE,MS_BINDING,MS_DELTA]);
 for(const [name,digest] of Object.entries(FIXED)){
  const info=safeFile(root,name);
  if(parsed.has(name))controls.set(name,readMsPlanControl(info.path,info.bytes,digest));
  else assert.equal(hashMsPlanFile(info.path,info.bytes),digest,`Input hash mismatch: ${name}`);
 }
 const base=JSON.parse(controls.get(MS_BASE)!.toString('utf8')) as Manifest;
 const binding=JSON.parse(controls.get(MS_BINDING)!.toString('utf8')) as Binding;
 const delta=JSON.parse(controls.get(MS_DELTA)!.toString('utf8')) as Delta;
 assert.equal(base.id,PUBLICATION);assert.equal(base.format,'curriculos-abertos/sharded-v1');
 assert.ok(Array.isArray(base.sources));const source=base.sources.filter(s=>s.id===SOURCE);
 assert.equal(source.length,1);assert.equal(source[0].sha256,PDF);assert.equal(source[0].local_path,binding.inputs.pdf.path);
 return collectMsPlanFiles(root,base,[...Object.entries(FIXED),...msDocumentaryPins(binding,delta)],reviewedPipelineSha256);
}

/** Rechecks all inputs and delegates copying to the registered child under the
 * existing QaRun lease. Receipt generation and admission are not enabled. */
export function materializeReviewedMs(qa:QaRun,child:string,reviewedPipelineSha256:string){
 const plan=reviewedMsInputPlan(qa.executor.root,reviewedPipelineSha256);
 const result=materializeReviewedInputs(qa,child,plan.files,plan.estimatedGrowthBytes,'reviewed_ms');
 return {...result,estimated_growth_bytes:plan.estimatedGrowthBytes,decoded_bytes:plan.decodedBytes};
}
