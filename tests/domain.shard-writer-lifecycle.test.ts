import {test} from 'node:test';
import assert from 'node:assert/strict';
import {lstat,mkdir,mkdtemp,readFile,readdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {writeShardedArtifact,rewritePrivateShardedManifest,type ShardedArtifactHeader} from '../src/domain/shard-writer';
import type {Learning,Source} from '../src/shared/contracts';

const source:Source={id:'lifecycle-source',uf:'BR',title:'Synthetic',issuer:'test',official_url:'https://example.org',artifact_url:'https://example.org/a.pdf',stages:['EF'],components:['Arte'],edition:'test',document_date:null,homologation_date:null,application_period:null,document_type:'test_fixture',normative_parts:['test'],redistribution:'test',collected_at:null,sha256:null,local_path:null,status:'test'};
const header:ShardedArtifactHeader={id:'test-lifecycle',schema_version:'1.0.0',created_at:'2026-10-28T00:00:00Z',extraction_revision:'test',mapping_revision:'test',sources:[source],coverage:[],changelog:[]};
const item:Learning={id:'one',curriculum_id:source.id,source_id:source.id,uf:'BR',code:'TEST',text:'Synthetic',normalized_text:'synthetic',editorial_note:null,kind:'habilidade',parent_id:null,positions:[{stage:'EF',component:'Arte',area:null,years:[1],year_label:'1º',age_group:null,period:null}],evidence:[{source_id:source.id,page:1,printed_page:null,section:null,excerpt:'Synthetic'}],extraction_revision:'test'};
async function* records(){yield item;}
async function* none(){return;}

test('managed sharded writes declare every exact new path before allocation and retain failure evidence',async()=>{
 await mkdir('var/jobs',{recursive:true});
 const run=await mkdtemp(resolve('var/jobs/shard-lifecycle-test-'));
 await writeFile(resolve(run,'retention.json'),JSON.stringify({owner:'domain.shard-writer-lifecycle.test',purpose:'Synthetic managed writer validation',decision:'retain',review:'Review before cleanup'})+'\n',{flag:'wx'});
 const root=resolve(run,'bundles');await mkdir(root);
 const declared:Array<{path:string;kind:string}>=[],completed=new Set<string>();
 const lifecycle={async beforeCreate(path:string,kind:'file'|'directory'){
  await assert.rejects(lstat(path),error=>(error as NodeJS.ErrnoException).code==='ENOENT');
  assert.equal(declared.some(row=>row.path===path),false,'path declared twice');declared.push({path,kind});
 },async afterCreate(path:string,kind:'file'|'directory'){
  assert.ok(declared.some(row=>row.path===path&&row.kind===kind));assert.ok(await lstat(path));completed.add(path);
 }};
 const output=await writeShardedArtifact(header,{items:records(),relations:none()},{root,directory:resolve(root,'result'),lifecycle});
 for(const row of declared){const info=await lstat(row.path);assert.equal(row.kind==='file'?info.isFile():info.isDirectory(),true,row.path);}
 assert.equal(completed.size,declared.length);
 async function inventory(directory:string):Promise<string[]>{const names=await readdir(directory,{withFileTypes:true}),paths:string[]=[];for(const entry of names){const path=resolve(directory,entry.name);paths.push(path);if(entry.isDirectory())paths.push(...await inventory(path));}return paths;}
 assert.deepEqual((await inventory(root)).sort(),declared.map(row=>row.path).sort());
 assert.ok(declared.some(row=>row.path===output.filename));
 const completedStage=(await readdir(root)).find(name=>name.startsWith('.sharded-writer-'));assert.ok(completedStage,'managed staging is retained');
 const stagePart=resolve(root,completedStage,'items-00001.jsonl.gz'),outputPart=resolve(output.manifest.parts[0].path),original=await readFile(outputPart);
 assert.notEqual((await lstat(stagePart)).ino,(await lstat(outputPart)).ino,'retained staging must not alias the final file');
 await writeFile(stagePart,'changed synthetic staging');assert.deepEqual(await readFile(outputPart),original);
 const failureRoot=resolve(run,'failure');await mkdir(failureRoot);
 const failed:Array<string>=[];
 await assert.rejects(writeShardedArtifact(header,{items:(async function*(){yield item;throw Error('fixture failure');})(),relations:none()},{root:failureRoot,directory:resolve(failureRoot,'result'),lifecycle:{beforeCreate(path){failed.push(path);},afterCreate(){}}}),/fixture failure/);
 const stage=(await readdir(failureRoot)).find(name=>name.startsWith('.sharded-writer-'));assert.ok(stage);
 assert.ok(failed.some(path=>path.startsWith(resolve(failureRoot,stage)+ '/')));
 assert.ok((await readdir(resolve(failureRoot,stage))).length>0,'partial shard retained for diagnosis');
 await assert.rejects(readFile(resolve(failureRoot,'result/snapshot.manifest.json')),error=>(error as NodeJS.ErrnoException).code==='ENOENT');
 const hookRoot=resolve(run,'hook-failure');await mkdir(hookRoot);let unfinished='';
 await assert.rejects(writeShardedArtifact(header,{items:records(),relations:none()},{root:hookRoot,directory:resolve(hookRoot,'result'),lifecycle:{beforeCreate(path,kind){if(kind==='file')unfinished=path;},afterCreate(_path,kind){if(kind==='file')throw Error('ledger unavailable');}}}),/ledger unavailable/);
 assert.ok(unfinished);assert.ok((await lstat(unfinished)).isFile(),'unconfirmed file must remain for reconciliation');
});

test('managed rewrite retains preimages and records incomplete checksum/manifest replacement',async()=>{
 await mkdir('var/jobs',{recursive:true});
 const run=await mkdtemp(resolve('var/jobs/shard-rewrite-test-'));
 await writeFile(resolve(run,'retention.json'),JSON.stringify({owner:'domain.shard-writer-lifecycle.test',purpose:'Synthetic managed rewrite validation',decision:'retain',review:'Review before cleanup'})+'\n',{flag:'wx'});
 const root=resolve(run,'bundles');await mkdir(root);
 const output=await writeShardedArtifact(header,{items:records(),relations:none()},{root,directory:resolve(root,'success')});
 const originalManifest=await readFile(output.filename);
 const events:string[]=[],created:string[]=[];
 const lifecycle={beforeCreate(path:string){events.push('create:'+path);created.push(path);},afterCreate(path:string){events.push('created:'+path);},beforeReplace(path:string){events.push('replace:'+path);},afterReplace(path:string){events.push('replaced:'+path);},afterMove(from:string,to:string){events.push('moved:'+from+'>'+to);}};
 const result=await rewritePrivateShardedManifest(output,{...output.manifest,coverage_statement:'revalidated'},lifecycle);
 assert.notEqual(result.sha256,output.sha256);
 assert.equal((await readFile(result.filename+'.sha256','utf8')).split(/\s+/)[0],result.sha256);
 const stage=created.find(path=>path.includes('.manifest-rewrite-')&&!path.includes('/preimage-')&&!path.includes('snapshot.'));assert.ok(stage);
 assert.deepEqual(await readFile(resolve(stage,'preimage-1')),originalManifest);
 assert.equal(events.filter(x=>x.startsWith('replace:')).length,2);
 assert.ok(events.lastIndexOf('replace:'+result.filename)<events.findIndex(x=>x.startsWith('moved:')),'both changes must be declared before first move');
 const interrupted=await writeShardedArtifact(header,{items:records(),relations:none()},{root,directory:resolve(root,'interrupted')});
 const oldManifest=await readFile(interrupted.filename);let replacements=0;const prior:string[]=[];
 await assert.rejects(rewritePrivateShardedManifest(interrupted,{...interrupted.manifest,coverage_statement:'new'}, {
  beforeCreate(path){prior.push(path);},afterCreate(){},beforeReplace(){},afterMove(){},afterReplace(){if(++replacements===1)throw Error('ledger interruption');},
 }),/ledger interruption/);
 assert.deepEqual(await readFile(interrupted.filename),oldManifest,'manifest remains old after failure immediately following sidecar replacement');
 assert.notEqual((await readFile(interrupted.filename+'.sha256','utf8')).split(/\s+/)[0],interrupted.sha256,'incomplete pair is visible and must remain blocked');
 assert.ok(prior.some(path=>path.includes('preimage-0'))&&prior.some(path=>path.includes('preimage-1')),'both preimages retained for adjudication');
 const raced=await writeShardedArtifact(header,{items:records(),relations:none()},{root,directory:resolve(root,'race')});
 await assert.rejects(rewritePrivateShardedManifest(raced,{...raced.manifest,coverage_statement:'new'}, {
  beforeCreate(){},async afterCreate(path,kind){if(kind==='file'&&path.includes('.manifest-replace-'))await writeFile(raced.filename+'.sha256','mutated');},beforeReplace(){},afterMove(){},afterReplace(){},
 }),/Artefato imutável já existe/);
 assert.equal((await readFile(raced.filename+'.sha256','utf8')),'mutated');
 const invalid=await writeShardedArtifact(header,{items:records(),relations:none()},{root,directory:resolve(root,'invalid-utf8')});
 await writeFile(invalid.filename+'.sha256',Buffer.concat([Buffer.from(invalid.sha256+'  x\n'),Buffer.from([0xff])]));
 await assert.rejects(rewritePrivateShardedManifest(invalid,{...invalid.manifest,coverage_statement:'new'},lifecycle));
});
