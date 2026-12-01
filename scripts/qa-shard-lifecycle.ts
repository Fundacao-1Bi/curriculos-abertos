/** Experimental ledger adapter for a managed private shard candidate.
 * It only registers resources: it does not authorize a DB import or make the
 * two-file manifest rewrite atomic. A failed transition requires adjudication.
 */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync} from 'node:fs';
import {relative,resolve,sep} from 'node:path';
import type {QaRun} from './qa-executor';
import type {ShardedArtifactResult,ShardedManifestRewriteLifecycle} from '../src/domain/shard-writer';

const hash=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
const inside=(base:string,path:string)=>path!==base&&relative(base,path)!==''&&!relative(base,path).startsWith('..'+sep)&&relative(base,path)!=='..';

/** Restrict the writer to an explicitly selected private output root. */
export function qaShardLifecycle(qa:QaRun,outputRoot:string):ShardedManifestRewriteLifecycle & {finalize(result:ShardedArtifactResult):void} {
 const root=resolve(outputRoot),workspace=resolve(qa.executor.root);
 assert.ok(inside(workspace,root),'Candidate root must be within the QA workspace');
 const created=new Map<string,{id:string;kind:'file'|'directory'}>();
 const replacements=new Map<string,{id:string;old:string;next:string}>();
 const pathAllowed=(value:string)=>{const path=resolve(value);assert.ok(path===root||inside(root,path),'Shard path outside private output root');return path;};
 const fileHash=(path:string)=>{const info=lstatSync(path);assert.ok(info.isFile()&&!info.isSymbolicLink(),'Shard file is not regular');return {sha256:hash(readFileSync(path)),bytes:info.size};};
 return {
  beforeCreate(value,kind){
   const path=pathAllowed(value);assert.ok(!created.has(path),'Candidate path declared twice');
   const id=`qa-shard-create-${hash(path)}`;
   qa.registerResource({kind:'shard-candidate-output',id,path,owned:true,disposition:'retain',metadata:{entry_kind:kind}});
   created.set(path,{id,kind});
  },
  afterCreate(value,kind){
   const path=pathAllowed(value),entry=created.get(path);assert.ok(entry&&entry.kind===kind,'Candidate output was not declared');
   const info=lstatSync(path,{bigint:true});assert.ok(!info.isSymbolicLink()&&(kind==='file'?info.isFile():info.isDirectory()),'Candidate output type changed');
   qa.markResource(entry.id,'retained',kind==='file'?fileHash(path):{device:String(info.dev),inode:String(info.ino)});
  },
  beforeReplace(value,previousSha256,nextSha256){
   const path=pathAllowed(value),entry=created.get(path);assert.ok(entry?.kind==='file','Only a file created by this run may be rewritten');
   assert.match(previousSha256,/^[a-f0-9]{64}$/);assert.match(nextSha256,/^[a-f0-9]{64}$/);
   assert.equal(fileHash(path).sha256,previousSha256,'Candidate preimage changed');assert.ok(!replacements.has(path),'Candidate replacement already planned');
   const id=`qa-shard-replace-${hash(path)}`;
   qa.registerResource({kind:'shard-candidate-replacement',id,path,owned:false,disposition:'retain',metadata:{previous_sha256:previousSha256,next_sha256:nextSha256}});
   replacements.set(path,{id,old:previousSha256,next:nextSha256});
  },
  afterReplace(value,previousSha256,nextSha256){
   const path=pathAllowed(value),entry=replacements.get(path);assert.ok(entry&&entry.old===previousSha256&&entry.next===nextSha256,'Candidate replacement was not declared');
   const actual=fileHash(path);assert.equal(actual.sha256,nextSha256,'Candidate replacement differs');qa.markResource(entry.id,'retained',{...actual,replacement_complete:true});
  },
  afterMove(fromValue,toValue){
   const from=pathAllowed(fromValue),to=pathAllowed(toValue),entry=created.get(from);assert.ok(entry?.kind==='file'&&replacements.has(to),'Undeclared replacement move');
   assert.throws(()=>lstatSync(from),error=>(error as NodeJS.ErrnoException).code==='ENOENT');
   qa.updateResource(entry.id,{metadata:{moved_to:to,observed_absent_after_move:true}});
  },
  finalize(result){
   const path=pathAllowed(result.filename),entry=created.get(path);
   assert.ok(entry?.kind==='file'&&path.endsWith('/snapshot.manifest.json'),'Final candidate manifest was not created by this run');
   const actual=fileHash(path);assert.equal(actual.sha256,result.sha256,'Final candidate manifest differs from result');
   const id=`qa-shard-final-${hash(path)}`;
   qa.registerResource({kind:'shard-candidate-final',id,path,owned:false,disposition:'retain',metadata:{sha256:actual.sha256,bytes:actual.bytes}});
   qa.markResource(id,'retained',{sha256:actual.sha256,bytes:actual.bytes});
  },
 };
}
