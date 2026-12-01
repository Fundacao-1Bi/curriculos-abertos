import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {mkdtemp,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {assertReplayManifestBinding,readReplayManifestFile} from '../src/domain/ingestion-update';
import type {ShardedManifest} from '../src/domain/shards';

const sha=(value:Buffer)=>createHash('sha256').update(value).digest('hex');
const manifest={id:'candidate',update_scope:{mode:'base-plus-source-update',affected_coverage_keys:['SP|EI']},coverage:[{ready:false}]} as unknown as ShardedManifest;

test('replay binds both candidate scope and supplied hash to the same manifest bytes',()=>{
 const bytes=Buffer.from(JSON.stringify(manifest));
 assert.doesNotThrow(()=>assertReplayManifestBinding(manifest,bytes,sha(bytes)));
 const compressed=gzipSync(bytes);assert.doesNotThrow(()=>assertReplayManifestBinding(manifest,compressed,sha(compressed)));
 assert.throws(()=>assertReplayManifestBinding(manifest,bytes,'0'.repeat(64)),/Checksum/);
 const forged={...manifest,update_scope:{mode:'base-plus-source-update',affected_coverage_keys:[]}} as unknown as ShardedManifest;
 assert.throws(()=>assertReplayManifestBinding(forged,bytes,sha(bytes)),/memória/);
 const malformed=Buffer.from('{invalid');assert.throws(()=>assertReplayManifestBinding(manifest,malformed,sha(malformed)),/JSON/);
});

test('replay reads a regular file with a hard byte ceiling',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'replay-binding-'));
 try{const path=join(dir,'manifest.json');await writeFile(path,'12345');
  assert.equal((await readReplayManifestFile(path,5)).toString(),'12345');
  await assert.rejects(readReplayManifestFile(path,4),/tamanho permitido/);
  await assert.rejects(readReplayManifestFile(dir,10),/tamanho permitido/);
 }finally{await rm(dir,{recursive:true,force:true});}
});
