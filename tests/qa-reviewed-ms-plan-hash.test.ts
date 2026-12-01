import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {hashMsPlanFile,readMsPlanControl} from '../scripts/qa-reviewed-ms-plan';

test('plan hashing accepts exact regular file and refuses FIFO, symlink and size drift',()=>{
 const root=mkdtempSync(join(tmpdir(),'qa-ms-hash-proof-'));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-ms-plan-hash.test.ts',purpose:'Bounded nonblocking file hashing controls',status:'retained',review:'Review before disposal'}));
 const path=join(root,'input'),fifo=join(root,'fifo'),link=join(root,'link');
 writeFileSync(path,'abc');execFileSync('mkfifo',[fifo]);symlinkSync(path,link);
 assert.equal(hashMsPlanFile(path,3),createHash('sha256').update('abc').digest('hex'));
 assert.throws(()=>hashMsPlanFile(path,2),/identity or size changed/);
 assert.throws(()=>hashMsPlanFile(fifo,0),/regular/);
 assert.throws(()=>hashMsPlanFile(link,3),/regular/);
});

test('control parsing uses authenticated bytes from one bounded read',()=>{
 const root=mkdtempSync(join(tmpdir(),'qa-ms-control-proof-'));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-ms-plan-hash.test.ts',purpose:'Authenticated control read controls',status:'retained',review:'Review before disposal'}));
 const path=join(root,'control.json'),original='{"version":1}',digest=createHash('sha256').update(original).digest('hex');
 writeFileSync(path,original);
 const bytes=readMsPlanControl(path,Buffer.byteLength(original),digest);
 writeFileSync(path,'{"version":2}');
 assert.deepEqual(JSON.parse(bytes.toString('utf8')),{version:1});
 assert.throws(()=>readMsPlanControl(path,Buffer.byteLength(original),digest),/hash mismatch/);
 assert.throws(()=>readMsPlanControl(path,64*1024**2+1,digest),/size/);
});
