import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {chmodSync,linkSync,mkdtempSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {MAX_PRIVATE_PROOF_BYTES,readPrivateProof} from '../scripts/qa-private-proof';

test('private proofs require a bounded owned regular file, not a symlink, hardlink, or FIFO',()=>{
 const dir=mkdtempSync(join(tmpdir(),'qa-private-proof-test-'));
 const path=join(dir,'proof');writeFileSync(path,'{"proof":true}',{mode:0o600});chmodSync(path,0o600);
 writeFileSync(join(dir,'retention.json'),JSON.stringify({owner:'qa-private-proof.test',purpose:'synthetic proof reader test',status:'retained',review:'before disposal'}),{mode:0o600});
 assert.equal(readPrivateProof(path).toString(),'{"proof":true}');
 const symlink=join(dir,'symlink');symlinkSync(path,symlink);assert.throws(()=>readPrivateProof(symlink));
 const hardlink=join(dir,'hardlink');linkSync(path,hardlink);assert.throws(()=>readPrivateProof(path));
 const insecure=join(dir,'insecure');writeFileSync(insecure,'{}',{mode:0o644});chmodSync(insecure,0o644);assert.throws(()=>readPrivateProof(insecure));
 const oversized=join(dir,'oversized');writeFileSync(oversized,Buffer.alloc(MAX_PRIVATE_PROOF_BYTES),{mode:0o600});chmodSync(oversized,0o600);assert.throws(()=>readPrivateProof(oversized));
 const fifo=join(dir,'fifo');execFileSync('mkfifo',[fifo]);assert.throws(()=>readPrivateProof(fifo));
});
