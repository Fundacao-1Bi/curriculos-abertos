/** Read small executor proofs without following a final symlink or blocking on a
 * FIFO. A file can change after fstat, so the byte limit also applies while
 * reading. This is not a replacement for trusted parent directories or a lock. */
import assert from 'node:assert/strict';
import {closeSync,constants,fstatSync,lstatSync,openSync,readSync} from 'node:fs';

export const MAX_PRIVATE_PROOF_BYTES=2_000_000;

export function readPrivateProof(path:string):Buffer {
 const fd=openSync(path,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
 try{
  const before=fstatSync(fd,{bigint:true});
  assert.ok(before.isFile()&&before.nlink===1n&&(before.mode&0o777n)===0o600n&&before.size<BigInt(MAX_PRIVATE_PROOF_BYTES),'Untrusted QA proof');
  if(process.getuid)assert.equal(before.uid,BigInt(process.getuid()),'Untrusted QA proof');
  const chunks:Buffer[]=[];let total=0;
  for(;;){
   // Read one byte beyond the maximum allowed size to detect concurrent growth.
   const chunk=Buffer.allocUnsafe(Math.min(64*1024,MAX_PRIVATE_PROOF_BYTES-total));
   const n=readSync(fd,chunk,0,chunk.length,null);
   if(n===0)break;
   total+=n;assert.ok(total<MAX_PRIVATE_PROOF_BYTES,'Untrusted QA proof');chunks.push(chunk.subarray(0,n));
  }
  const after=fstatSync(fd,{bigint:true});
  const pathAfter=lstatSync(path,{bigint:true});
  assert.ok(after.isFile()&&after.nlink===1n&&(after.mode&0o777n)===0o600n&&(!process.getuid||after.uid===BigInt(process.getuid())),'Untrusted QA proof');
  assert.ok(before.dev===after.dev&&before.ino===after.ino&&before.size===after.size&&before.mtimeNs===after.mtimeNs&&before.ctimeNs===after.ctimeNs&&BigInt(total)===after.size,'QA proof changed while reading');
  assert.ok(pathAfter.isFile()&&pathAfter.dev===after.dev&&pathAfter.ino===after.ino&&pathAfter.uid===after.uid&&pathAfter.mode===after.mode&&pathAfter.nlink===after.nlink&&pathAfter.size===after.size&&pathAfter.mtimeNs===after.mtimeNs&&pathAfter.ctimeNs===after.ctimeNs,'QA proof path changed while reading');
  return Buffer.concat(chunks,total);
 }finally{closeSync(fd);}
}
