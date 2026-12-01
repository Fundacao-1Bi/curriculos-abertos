/** Copy one already registered, reviewed input. The caller must authenticate
 * the execution lease and watchdog and verify the registered source/target.
 * This low-level module does not itself grant materialization authority. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {closeSync,constants,fstatSync,fsyncSync,lstatSync,openSync,readSync,realpathSync,writeSync} from 'node:fs';
import {dirname,relative,resolve,sep} from 'node:path';

export type ReviewedFile={path:string;sha256:string;bytes:number};
const same=(a:ReturnType<typeof stat>,b:ReturnType<typeof stat>)=>a.dev===b.dev&&a.ino===b.ino&&a.size===b.size&&a.mtimeNs===b.mtimeNs&&a.ctimeNs===b.ctimeNs;
const stat=(path:string)=>lstatSync(path,{bigint:true});
function inside(root:string,name:string){
 assert.ok(name&&!name.includes('\\')&&!name.startsWith('/')&&!name.split('/').some(x=>!x||x==='.'||x==='..'),'Invalid reviewed input path');
 const path=resolve(root,name),rel=relative(root,path);assert.ok(rel&&rel!=='..'&&!rel.startsWith('..'+sep),'Reviewed input escaped root');return path;
}
function hashOpenFile(path:string,expected:ReviewedFile,created:ReturnType<typeof stat>):string{
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK),buf=Buffer.allocUnsafe(1024*1024),h=createHash('sha256');let size=0;
 try{const first=fstatSync(fd,{bigint:true}),atPath=stat(path);assert.ok(first.isFile()&&first.nlink===1n&&!atPath.isSymbolicLink()&&same(first,atPath)&&same(first,created)&&first.size===BigInt(expected.bytes),'Reviewed copy identity mismatch');
  for(let n;(n=readSync(fd,buf,0,buf.length,null))>0;){size+=n;assert.ok(size<=expected.bytes,'Reviewed copy grew');h.update(buf.subarray(0,n));}
  const last=fstatSync(fd,{bigint:true}),atEnd=stat(path);assert.ok(last.isFile()&&last.nlink===1n&&atEnd.nlink===1n&&!atEnd.isSymbolicLink()&&same(first,last)&&same(last,atEnd)&&size===expected.bytes,'Reviewed copy changed');return h.digest('hex');
 }finally{closeSync(fd);}
}
/** Copies without overwrite. A failure intentionally leaves any partial file
 * for the owning run's reconciliation; this function never deletes it. */
export function copyReviewedFile(root:string,workspace:string,item:ReviewedFile){
 root=realpathSync(root);workspace=realpathSync(workspace);
 assert.ok(item&&typeof item.path==='string'&&/^[a-f0-9]{64}$/.test(item.sha256)&&Number.isSafeInteger(item.bytes)&&item.bytes>=0,'Invalid reviewed input');
 const source=inside(root,item.path),destination=inside(workspace,item.path);
 assert.equal(realpathSync(source),source,'Source is not canonical');assert.equal(realpathSync(dirname(destination)),dirname(destination),'Destination parent is not canonical');
 const from=openSync(source,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);let to:number|undefined;
 try{
  const before=fstatSync(from,{bigint:true}),sourcePath=stat(source);assert.ok(before.isFile()&&!sourcePath.isSymbolicLink()&&same(before,sourcePath)&&before.size===BigInt(item.bytes),'Source identity mismatch');
  to=openSync(destination,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);
  const buffer=Buffer.allocUnsafe(1024*1024),hash=createHash('sha256');let count=0;
  for(let n;(n=readSync(from,buffer,0,buffer.length,null))>0;){count+=n;assert.ok(count<=item.bytes,'Source grew');hash.update(buffer.subarray(0,n));let written=0;while(written<n){const nwrite=writeSync(to,buffer,written,n-written);assert.ok(nwrite>0,'Copy made no progress');written+=nwrite;}}
  const after=fstatSync(from,{bigint:true}),endPath=stat(source);assert.ok(after.isFile()&&!endPath.isSymbolicLink()&&same(before,after)&&same(after,endPath)&&count===item.bytes,'Source changed during copy');
  assert.equal(hash.digest('hex'),item.sha256,'Source hash mismatch');fsyncSync(to);
  const created=fstatSync(to,{bigint:true}),atPath=stat(destination);
  assert.ok(created.isFile()&&created.nlink===1n&&same(created,atPath),'Created destination identity changed');
  assert.equal(hashOpenFile(destination,item,created),item.sha256,'Destination hash mismatch');
  assert.ok(same(created,fstatSync(to,{bigint:true}))&&same(created,stat(destination)),'Destination changed during verification');
  const parent=openSync(dirname(destination),constants.O_RDONLY|constants.O_NOFOLLOW);
  try{fsyncSync(parent);}finally{closeSync(parent);}
  return {path:item.path,bytes:count,sha256:item.sha256,identity:created};
 }finally{if(to!==undefined)closeSync(to);closeSync(from);}
}

/** Re-read the whole destination after all copies, bound to the inode and
 * metadata verified at creation. This detects intervening modification; it
 * does not fence another same-UID process during later consumption. */
export function verifyReviewedCopy(workspace:string,item:ReviewedFile,identity:ReturnType<typeof stat>){
 workspace=realpathSync(workspace);const destination=inside(workspace,item.path);
 assert.equal(realpathSync(destination),destination,'Destination is not canonical');
 assert.equal(hashOpenFile(destination,item,identity),item.sha256,'Final destination hash mismatch');
}
