import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,mkdirSync,readFileSync,symlinkSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {copyReviewedFile,verifyReviewedCopy} from '../scripts/qa-reviewed-copy-file';
import {reviewedCopyBytes} from '../scripts/qa-reviewed-copy-plan';

const sha=(value:string)=>createHash('sha256').update(value).digest('hex');
test('reviewed file copy is bounded, verifies content and never overwrites',()=>{
 const root=mkdtempSync(join(tmpdir(),'qa-reviewed-copy-file-'));
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-copy-file.test.ts',purpose:'synthetic reviewed copy test',status:'retain',reason:'diagnostic evidence',review_event:'review before disposal'}));
 const source=join(root,'source'),workspace=join(root,'workspace');mkdirSync(source);mkdirSync(workspace);
 writeFileSync(join(source,'item'),'currículo');
 const item={path:'item',bytes:Buffer.byteLength('currículo'),sha256:sha('currículo')};
 const copied=copyReviewedFile(source,workspace,item);assert.deepEqual({path:copied.path,bytes:copied.bytes,sha256:copied.sha256},item);assert.equal(readFileSync(join(workspace,'item'),'utf8'),'currículo');
 verifyReviewedCopy(workspace,item,copied.identity);
 assert.throws(()=>copyReviewedFile(source,workspace,item));
 assert.throws(()=>copyReviewedFile(source,workspace,{...item,path:'../outside'}));
 symlinkSync(join(source,'item'),join(source,'alias'));
 assert.throws(()=>copyReviewedFile(source,workspace,{...item,path:'alias'}));
 writeFileSync(join(source,'bad'),'wrong');assert.throws(()=>copyReviewedFile(source,workspace,{path:'bad',bytes:5,sha256:sha('other')}));
 assert.equal(readFileSync(join(source,'bad'),'utf8'),'wrong');
 assert.equal(readFileSync(join(workspace,'bad'),'utf8'),'wrong','Failed copy must remain for adjudication');
 writeFileSync(join(source,'later'),'second');copyReviewedFile(source,workspace,{path:'later',bytes:6,sha256:sha('second')});
 writeFileSync(join(workspace,'item'),'alteração');
 assert.throws(()=>verifyReviewedCopy(workspace,item,copied.identity),'A previously copied destination changed before final verification');
});

test('copy inventory must fit the reserved growth and have unique safe paths',()=>{
 const file={path:'a',bytes:5,sha256:sha('alpha')},budget={required_free_bytes:30,reserve_bytes:20};
 assert.equal(reviewedCopyBytes([file],10,budget),5);
 assert.throws(()=>reviewedCopyBytes([file],4,budget),/estimated growth/);
 assert.throws(()=>reviewedCopyBytes([file],11,budget),/reserved growth/);
 assert.throws(()=>reviewedCopyBytes([file,file],10,budget),/Duplicate/);
 assert.throws(()=>reviewedCopyBytes([{...file,path:'../a'}],10,budget),/Invalid copy item/);
 assert.throws(()=>reviewedCopyBytes([{...file,bytes:Number.MAX_SAFE_INTEGER},{...file,path:'b'}],Number.MAX_SAFE_INTEGER,{required_free_bytes:Number.MAX_SAFE_INTEGER,reserve_bytes:0}),/overflow/);
});
