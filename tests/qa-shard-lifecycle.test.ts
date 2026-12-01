import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,lstatSync} from 'node:fs';
import {resolve} from 'node:path';
import {qaShardLifecycle} from '../scripts/qa-shard-lifecycle';
import {assertNoUnadjudicatedShardResources,verifyManagedShardCompletion,type QaResource,type QaRun} from '../scripts/qa-executor';
import {rewritePrivateShardedManifest,writeShardedArtifact,type ShardedArtifactHeader} from '../src/domain/shard-writer';
import type {Learning,Source} from '../src/shared/contracts';

test('QA lifecycle declares paths and replacement preimages, and rejects drift',async()=>{
 mkdirSync('var/jobs',{recursive:true});const run=mkdtempSync(resolve('var/jobs/qa-shard-lifecycle-test-'));
 writeFileSync(resolve(run,'retention.json'),JSON.stringify({owner:'qa-shard-lifecycle.test',purpose:'Synthetic ledger adapter',decision:'retain',review:'Review before cleanup'})+'\n',{flag:'wx'});
 const entries:Array<Record<string,unknown>>=[];
 const qa={executor:{root:process.cwd()},registerResource(value:Record<string,unknown>){entries.push({...value});},markResource(id:string,status:string,metadata:Record<string,unknown>){entries.push({id,status,metadata});},updateResource(id:string,update:unknown){entries.push({id,update});}} as unknown as QaRun;
 const lifecycle=qaShardLifecycle(qa,run),file=resolve(run,'candidate.json'),temp=resolve(run,'replace.tmp');
 await lifecycle.beforeCreate(file,'file');assert.equal(entries[0].path,file);writeFileSync(file,'old');await lifecycle.afterCreate(file,'file');
 const digest=(value:string)=>createHash('sha256').update(value).digest('hex');
 await assert.rejects(Promise.resolve().then(()=>lifecycle.beforeReplace(file,digest('wrong'),digest('new'))),/preimage changed/);
 await lifecycle.beforeReplace(file,digest('old'),digest('new'));
 await lifecycle.beforeCreate(temp,'file');writeFileSync(temp,'new');await lifecycle.afterCreate(temp,'file');
 // A move is acknowledged only after the temporary path disappears.
 await assert.rejects(Promise.resolve().then(()=>lifecycle.afterMove(temp,file)));
 assert.equal(readFileSync(file,'utf8'),'old');
 assert.throws(()=>lifecycle.beforeCreate(resolve(run,'../escape'),'file'),/outside private output root/);
});

test('managed writer and rewrite use the QA ledger adapter in sequence',async()=>{
 mkdirSync('var/jobs',{recursive:true});const run=mkdtempSync(resolve('var/jobs/qa-shard-chain-test-'));
 writeFileSync(resolve(run,'retention.json'),JSON.stringify({owner:'qa-shard-lifecycle.test',purpose:'Synthetic managed chain',decision:'retain',review:'Review before cleanup'})+'\n',{flag:'wx'});
 const root=resolve(run,'bundles');mkdirSync(root);const records=new Map<string,Record<string,unknown>>();
 const qa={executor:{root:process.cwd()},registerResource(value:Record<string,unknown>){assert.ok(!records.has(value.id as string));if(value.owned)assert.throws(()=>lstatSync(value.path as string),error=>(error as NodeJS.ErrnoException).code==='ENOENT');records.set(value.id as string,{...value,status:'planned'});},markResource(id:string,status:string,metadata:Record<string,unknown>){const entry=records.get(id);assert.ok(entry);entry.status=status;entry.metadata={...(entry.metadata as object),...metadata};},updateResource(id:string,update:{metadata:Record<string,unknown>}){const entry=records.get(id);assert.ok(entry);entry.metadata={...(entry.metadata as object),...update.metadata};entry.update=update;}} as unknown as QaRun;
 const source:Source={id:'fixture-source',uf:'BR',title:'Test',issuer:'Test',official_url:'https://example.org',artifact_url:'https://example.org/a.pdf',stages:['EF'],components:['Arte'],edition:'x',document_date:null,homologation_date:null,application_period:null,document_type:'test_fixture',normative_parts:['test'],redistribution:'test',collected_at:null,sha256:null,local_path:null,status:'test'};
 const header:ShardedArtifactHeader={id:'fixture',schema_version:'1.0.0',created_at:'2026-10-28T00:00:00Z',extraction_revision:'test',mapping_revision:'test',sources:[source],coverage:[],changelog:[]};
 const item:Learning={id:'one',curriculum_id:source.id,source_id:source.id,uf:'BR',code:'TEST',text:'Synthetic',normalized_text:'synthetic',editorial_note:null,kind:'habilidade',parent_id:null,positions:[{stage:'EF',component:'Arte',area:null,years:[1],year_label:'1º',age_group:null,period:null}],evidence:[{source_id:source.id,page:1,printed_page:null,section:null,excerpt:'Synthetic'}],extraction_revision:'test'};
 async function* items(){yield item;}async function* relations(){return;}
 const lifecycle=qaShardLifecycle(qa,root);
 const output=await writeShardedArtifact(header,{items:items(),relations:relations()},{root,directory:resolve(root,'candidate'),lifecycle});
 const result=await rewritePrivateShardedManifest(output,{...output.manifest,coverage_statement:'fixture'},lifecycle);
 lifecycle.finalize(result);
 assert.notEqual(result.sha256,output.sha256);
 const replacements=[...records.values()].filter(row=>row.kind==='shard-candidate-replacement');
 assert.equal(replacements.length,2);assert.ok(replacements.every(row=>row.status==='retained'));
 const moved=[...records.values()].filter(row=>row.update);assert.equal(moved.length,2);
 const resources=[...records.values()] as unknown as QaResource[];
 verifyManagedShardCompletion(process.cwd(),resources);
 assert.throws(()=>assertNoUnadjudicatedShardResources(resources),/explicit adjudication/);
 const stageOnly=resources.filter(row=>row.kind==='shard-candidate-output'&&row.metadata?.entry_kind==='directory').slice(0,1);
 assert.throws(()=>verifyManagedShardCompletion(process.cwd(),stageOnly),/final manifest is missing/);
 const part=resources.find(row=>row.path?.endsWith('/candidate/items-00001.jsonl.gz'))!;
 assert.throws(()=>verifyManagedShardCompletion(process.cwd(),resources.filter(row=>row!==part)),/part was not retained/);
 const partial=resources.map(row=>({...row,metadata:{...row.metadata}}));
 partial.find(row=>row.kind==='shard-candidate-replacement')!.status='planned';
 assert.throws(()=>verifyManagedShardCompletion(process.cwd(),partial),/replacement is incomplete/);
 assert.throws(()=>assertNoUnadjudicatedShardResources(partial),/explicit adjudication/);
 writeFileSync(result.filename+'.sha256','wrong');
 assert.throws(()=>verifyManagedShardCompletion(process.cwd(),resources),/hash changed|hash differs/);
});
