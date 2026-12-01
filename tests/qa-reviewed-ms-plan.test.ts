import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,mkdirSync,writeFileSync,symlinkSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {collectMsPlanFiles,msDocumentaryPins,MS_BASE,MS_BINDING} from '../scripts/qa-reviewed-ms-plan';

const sha=(c:string)=>c.repeat(64);
function fixture(){
 const inputs={bundle:{path:MS_BASE,sha256:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'},
  pdf:{path:'data/raw/MS/source.pdf',sha256:'176d738032cba747e02e1ce2c73bb1a7e8d2d0e1d7f875340a2215e599e37271'},
  adapter:{path:'data/manifests/adapter.json',sha256:sha('a')},census:{path:'docs/census.json',sha256:sha('b')},
  tables:{path:'docs/tables.json',sha256:sha('c')},history:{path:'docs/history.json',sha256:sha('d')},peer:{path:'docs/peer.json',sha256:sha('e')}};
 return {binding:{source_id:'ms-cr-eief-v110',publication:'ca-update-eca79f490623fc39addc954989d5e83f',inputs,script_sha256:sha('f')},
  delta:{source_id:'ms-cr-eief-v110',publication:'ca-update-eca79f490623fc39addc954989d5e83f',manifest_sha256:inputs.bundle.sha256,
   binding_sha256:'f017d4f7265582e40d1f6ea4dd1b4adcbb63c2559725afdc2cabd7283ec7dbc6',pdf_sha256:inputs.pdf.sha256,
   adapter_sha256:inputs.adapter.sha256,script_sha256:sha('0')}};
}
type TestBinding=ReturnType<typeof fixture>['binding'];

test('MS documentary inventory includes source, review inputs and producing scripts',()=>{
 const {binding,delta}=fixture();const pins=msDocumentaryPins(binding,delta);assert.equal(pins.length,9);
 assert.ok(pins.some(([path,hash])=>path===binding.inputs.pdf.path&&hash===binding.inputs.pdf.sha256));
 assert.ok(pins.some(([path])=>path.endsWith('/prepare_position_delta.py')));
 assert.ok(!pins.some(([path])=>path===MS_BINDING));
});

test('MS documentary inventory rejects mismatched identity and incomplete evidence',()=>{
 for(const mutate of [
  (b:TestBinding)=>b.inputs.pdf.sha256=sha('0'),
  (b:TestBinding)=>b.inputs.bundle.path='data/bundles/other.json',
  (b:TestBinding)=>Reflect.deleteProperty(b.inputs,'peer'),
  (b:TestBinding)=>b.inputs.peer.path='../outside',
  (b:TestBinding)=>b.inputs.peer.path=b.inputs.census.path,
  (b:TestBinding)=>b.source_id='other',
 ]){const {binding,delta}=fixture();mutate(binding);assert.throws(()=>msDocumentaryPins(binding,delta));}
 const {binding,delta}=fixture();delta.adapter_sha256=sha('1');assert.throws(()=>msDocumentaryPins(binding,delta));
});

test('MS planner hashes complete synthetic inventory, rejects drift, symlinks and insufficient identity',()=>{
 const root=mkdtempSync(join(tmpdir(),'ms-receipt-plan-test-'));let passed=false;
 const digest=(v:string)=>createHash('sha256').update(v).digest('hex');
 try{
  for(const dir of ['pipeline','data/bundles/fake','data/schema','docs'])mkdirSync(join(root,dir),{recursive:true});
  writeFileSync(join(root,'pipeline/one.py'),'pass\n');writeFileSync(join(root,'docs/proof.txt'),'evidence');
  writeFileSync(join(root,'data/schema/schema.json'),'schema');writeFileSync(join(root,'data/bundles/fake/items.gz'),'shard');
  const pipelineHash=digest(`one.py:${digest('pass\n')}\n`);
  const manifest={id:'synthetic',format:'curriculos-abertos/sharded-v1',schema_path:'data/schema/schema.json',schema_sha256:digest('schema'),sources:[],
   parts:[{kind:'items',path:'data/bundles/fake/items.gz',sha256:digest('shard'),bytes:5,decoded_bytes:123}]};
  const pins:[string,string][]=[['docs/proof.txt',digest('evidence')]];
  const plan=collectMsPlanFiles(root,manifest,pins,pipelineHash);
  assert.equal(plan.files.length,4);assert.equal(plan.decodedBytes,123);
  assert.equal(plan.copiedBytes,5+6+8+5);assert.ok(plan.estimatedGrowthBytes>=4*1024**3);
  assert.throws(()=>collectMsPlanFiles(root,manifest,pins,'0'.repeat(64)),/Pipeline differs/);
  assert.throws(()=>collectMsPlanFiles(root,manifest,[['../outside',digest('x')]],pipelineHash),/Invalid input path/);
  writeFileSync(join(root,'docs/proof.txt'),'tampered');
  assert.throws(()=>collectMsPlanFiles(root,manifest,pins,pipelineHash),/hash mismatch/);
  rmSync(join(root,'docs/proof.txt'));symlinkSync(join(root,'data/schema/schema.json'),join(root,'docs/proof.txt'));
  assert.throws(()=>collectMsPlanFiles(root,manifest,pins,pipelineHash),/symlinked/);
  passed=true;
 }finally{if(passed)rmSync(root,{recursive:true});else process.stderr.write(`Fixture MS retida para revisão: ${root}\n`);}
});
