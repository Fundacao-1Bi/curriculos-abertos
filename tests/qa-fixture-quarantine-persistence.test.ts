import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,writeFileSync,symlinkSync,realpathSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {persistQuarantineRecord} from '../scripts/qa-fixture-quarantine-persistence';

test('registros exclusivos de quarentena são preservados e recusam substituição',()=>{
 const dir=mkdtempSync(join(realpathSync(tmpdir()),'qa-quarantine-persistence-'));
 writeFileSync(join(dir,'fixture-retention.json'),JSON.stringify({owner:'qa-fixture-quarantine-persistence.test',purpose:'Test exclusive durable intent and receipt',resources:['quarantine-intent.json','quarantine-receipt.json','linked'],status:'retained',decision:'Preserve synthetic evidence for review'})+'\n',{mode:0o600});
 const intent={schema:'test-intent',barrier:'unknown'};
 persistQuarantineRecord(dir,'quarantine-intent.json',intent);
 assert.deepEqual(JSON.parse(readFileSync(join(dir,'quarantine-intent.json'),'utf8')),intent);
 assert.throws(()=>persistQuarantineRecord(dir,'quarantine-intent.json',{overwritten:true}));
 assert.deepEqual(JSON.parse(readFileSync(join(dir,'quarantine-intent.json'),'utf8')),intent);
 symlinkSync(dir,join(dir,'linked'));
 assert.throws(()=>persistQuarantineRecord(join(dir,'linked'),'quarantine-receipt.json',{}));
 persistQuarantineRecord(dir,'quarantine-receipt.json',{reconciled:false});
 assert.deepEqual(JSON.parse(readFileSync(join(dir,'quarantine-receipt.json'),'utf8')),{reconciled:false});
});
