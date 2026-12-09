import test from 'node:test';
import assert from 'node:assert/strict';
import {join} from 'node:path';
import {DF_BASE_SHA,DF_PDF,DF_PDF_SHA,validateDfControls,assertDfMaterializationMatchesPlan,validateDfCopyInventory} from '../scripts/qa-reviewed-df-plan';
import {runReviewedDf,validateReviewedDfWorkerResult} from '../scripts/qa-reviewed-df-run';
import {QaExecutor,assertHostReceiptDockerEnvironment,hostReceiptEnvironment,isHostReceiptCommand,assertReviewedDfResultOutput} from '../scripts/qa-executor';
import {createHash} from 'node:crypto';

test('DF controls reject a wrong source, page, review state or incomplete binding', () => {
 const publication = 'ca-update-eca79f490623fc39addc954989d5e83f';
 const source = {id: 'df-cm-ei-2018', uf: 'DF', local_path: DF_PDF, sha256: DF_PDF_SHA};
 const base = {id: publication, format: 'curriculos-abertos/sharded-v1', sources: [source]};
 const provenance = {source_id: source.id, base_manifest_sha256: DF_BASE_SHA, source_pdf_sha256: DF_PDF_SHA};
 const draft = {...provenance, page: 100, postimages: [{id: 'first'}, {id: 'second'}]};
 const plan = {...provenance, status: 'draft_not_accepted', retained_other_sample_count: 44};
 const binding = {
  publication, source_id: source.id, manifest_sha256: DF_BASE_SHA, source_sha256: DF_PDF_SHA,
  sample_count: 45, samples: Array.from({length: 45}, (_, index) => ({id: index + 1})),
 };
 validateDfControls(base, draft, plan, binding);
 assert.throws(() => validateDfControls({...base, sources: [{...source, uf: 'GO'}]}, draft, plan, binding));
 assert.throws(() => validateDfControls(base, {...draft, page: 101}, plan, binding));
 assert.throws(() => validateDfControls(base, draft, {...plan, status: 'approved'}, binding));
 assert.throws(() => validateDfControls(base, draft, plan, {...binding, samples: binding.samples.slice(1)}));
});

test('DF completion refuses a reported manifest different from the retained output',()=>{
 const directory='/tmp/qa-reviewed-df-example',publication='ca-'+'1'.repeat(20),digest='2'.repeat(64);
 const inputs={reviewed_df_result_publication:publication,reviewed_df_result_manifest_sha256:digest};
 const output={kind:'receipt-output',id:'manifest',owned:true,disposition:'retain' as const,path:join(directory,'receipt-workspace/data/bundles',`${publication}.manifest.json`),metadata:{observed_exists:true,observed_type:'file',observed_sha256:digest}};
 assert.doesNotThrow(()=>assertReviewedDfResultOutput(directory,inputs,[output]));
 assert.throws(()=>assertReviewedDfResultOutput(directory,inputs,[{...output,metadata:{...output.metadata,observed_sha256:'3'.repeat(64)}}]));
 assert.throws(()=>assertReviewedDfResultOutput(directory,inputs,[{...output,path:join(directory,'other.manifest.json')}]));
 assert.throws(()=>assertReviewedDfResultOutput(directory,inputs,[]));
});

test('host receipt environment contains only fixed paths, lease and safe Python settings',()=>{
 const env=hostReceiptEnvironment('/workspace','qa-reviewed-df-test','secret',42,'/user');
 assert.deepEqual(env,{PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',NODE_ENV:'production',HOME:'/user',PYTHONPATH:'',PYTHONHOME:'',PYTHONNOUSERSITE:'1',PYTHONDONTWRITEBYTECODE:'1',QA_EXECUTOR_ROOT:'/workspace',QA_EXECUTOR_RUN_ID:'qa-reviewed-df-test',QA_EXECUTOR_TOKEN:'secret',QA_EXECUTOR_PARENT_PID:'42'});
 for(const name of ['NODE_OPTIONS','NODE_PATH','PYTHONSTARTUP','PYTHONWARNINGS','LD_PRELOAD','DYLD_INSERT_LIBRARIES','DOCKER_HOST'])assert.equal(env[name],undefined);
});

test('host-only admission refuses daemon overrides and a different Docker executable',()=>{
 const good={PATH:'/local/bin',NODE_ENV:'test'} as NodeJS.ProcessEnv;
 assert.doesNotThrow(()=>assertHostReceiptDockerEnvironment(good,()=>'/docker'));
 for(const name of ['DOCKER_HOST','DOCKER_CONTEXT','DOCKER_CONFIG','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH','DOCKER_API_VERSION','DOCKER_CUSTOM_HEADERS'])
  assert.throws(()=>assertHostReceiptDockerEnvironment({...good,[name]:''},()=>'/docker'));
 assert.throws(()=>assertHostReceiptDockerEnvironment(good,path=>path==='/local/bin'?'/docker-a':'/docker-b'));
});

test('DF admission rejects Docker endpoint override before calling the worker',async()=>{
 const previous=process.env.DOCKER_HOST;process.env.DOCKER_HOST='tcp://invalid.example:2375';let called=false;
 try{
  await assert.rejects(new QaExecutor().run({kind:'reviewed-df',purpose:'synthetic rejection',owner:'test',requiresDocker:true,hostReceiptProjects:[{name:'curriculos-abertos-clean-one',identity_sha256:'a'.repeat(64)},{name:'curriculos-abertos-clean-two',identity_sha256:'b'.repeat(64)}]},()=>{called=true;}),/cannot bind explicit DOCKER_HOST/);
  assert.equal(called,false);
 }finally{if(previous===undefined)delete process.env.DOCKER_HOST;else process.env.DOCKER_HOST=previous;}
});

test('DF only admits its exact planner and worker commands',()=>{
 const root=process.cwd(),dir=join(root,'var/jobs/qa-reviewed-df-test');
 const planner=join(root,'scripts/qa-reviewed-df-plan-child.ts');
 const worker=join(dir,'receipt-workspace/pipeline/qa_reviewed_df_entry.py');
 const python=join(root,'var/venv-pipeline/bin/python');
 assert.equal(isHostReceiptCommand(root,dir,process.execPath,['--import','tsx',planner],'reviewed-df'),true);
 const copier=join(root,'scripts/qa-reviewed-copy-child.ts');
 assert.equal(isHostReceiptCommand(root,dir,process.execPath,['--import','tsx',copier],'reviewed-df'),true);
 assert.equal(isHostReceiptCommand(root,dir,process.execPath,['--import','tsx',copier],'reviewed-pe'),false);
 assert.equal(isHostReceiptCommand(root,dir,process.execPath,['--import','tsx',copier,'extra'],'reviewed-df'),false);
 assert.equal(isHostReceiptCommand(root,dir,python,['-B',worker],'reviewed-df'),true);
 assert.equal(isHostReceiptCommand(root,dir,python,['-B',worker],'reviewed-pe'),false);
 assert.equal(isHostReceiptCommand(root,dir,python,['-B',worker,'extra'],'reviewed-df'),false);
});

test('DF copier independently binds the fixed inventory and full planner receipt',()=>{
 const h=(s:string)=>createHash('sha256').update(s).digest('hex');const a='a'.repeat(64),b='b'.repeat(64),c='c'.repeat(64);
 const expected={pins:{'control.json':a},parts:[{path:'part.gz',sha256:b,bytes:2,decoded_bytes:3}],schema:{path:'schema.json',sha256:c},pipelineNames:['entry.py']};
 const files=[{path:'control.json',sha256:a,bytes:1},{path:'part.gz',sha256:b,bytes:2},{path:'schema.json',sha256:c,bytes:1},{path:'pipeline/entry.py',sha256:a,bytes:1}];
 const pipeline=h(`entry.py:${a}\n`),growth=4*1024**3;
 const plan={source:'df-cm-ei-2018',base:'ca-update-eca79f490623fc39addc954989d5e83f',files,copiedBytes:5,decodedBytes:3,estimatedGrowthBytes:growth,reviewedPipelineSha256:pipeline};
 const inputs={reviewed_pipeline_sha256:pipeline,reviewed_df_estimated_growth_bytes:growth,reviewed_df_verified_plan_sha256:h(JSON.stringify(plan))};
 assert.doesNotThrow(()=>validateDfCopyInventory(files,'qa-reviewed-df-test',inputs,expected));
 assert.throws(()=>validateDfCopyInventory([...files,{path:'private.txt',sha256:a,bytes:1}],'qa-reviewed-df-test',inputs,expected));
 assert.throws(()=>validateDfCopyInventory(files.map((f,i)=>i===1?{...f,sha256:c}:f),'qa-reviewed-df-test',inputs,expected));
 assert.throws(()=>validateDfCopyInventory(files,'qa-reviewed-df-test',{...inputs,reviewed_df_verified_plan_sha256:b},expected));
 assert.throws(()=>validateDfCopyInventory(files,'qa-reviewed-df-test',{...inputs,reviewed_df_estimated_growth_bytes:growth+1},expected));
});

test('DF orchestrator refuses before executor until copying is supervised',async(t)=>{
 const options={owner:'synthetic',reviewedPipelineSha256:'a'.repeat(64),growthBytes:4*1024**3,hostReceiptProjects:[{name:'curriculos-abertos-clean-one',identity_sha256:'a'.repeat(64)},{name:'curriculos-abertos-clean-two',identity_sha256:'b'.repeat(64)}]};
 const executor=new QaExecutor();
 const run=t.mock.method(executor,'run',()=>{throw Error('unexpected executor invocation');});
 await assert.rejects(runReviewedDf(options,executor),/independently supervised copier/);
 await assert.rejects(runReviewedDf({...options,growthBytes:1},executor));
 assert.equal(run.mock.callCount(),0);
});

test('DF materialization must match the supervised plan and budget',()=>{
 const plan={files:[{path:'a',sha256:'a'.repeat(64),bytes:5}],estimatedGrowthBytes:4096};
 const hash=createHash('sha256').update(JSON.stringify(plan.files)).digest('hex');
 assert.doesNotThrow(()=>assertDfMaterializationMatchesPlan(plan,{plan_sha256:hash,estimated_growth_bytes:4096}));
 assert.throws(()=>assertDfMaterializationMatchesPlan(plan,{plan_sha256:hash,estimated_growth_bytes:4097}));
 assert.throws(()=>assertDfMaterializationMatchesPlan(plan,{plan_sha256:'b'.repeat(64),estimated_growth_bytes:4096}));
});

test('DF worker response must bind the validated receipt and keep successor preservation pending',()=>{
 const publication='ca-'+'1'.repeat(20),digest='2'.repeat(64);
 const result={publication,manifest_sha256:digest,validation:{status:'verified_integrity',publication,artifact_sha256:digest,artifact:`data/bundles/${publication}.manifest.json`,format:'curriculos-abertos/sharded-v1',item_count:2,source_count:2,relation_count:0,parts:1},preservation:{status:'not_yet_proven_in_successor',target:'df-cm-ei-2018'}};
 const plan_json=JSON.stringify({publication,manifest_path:result.validation.artifact,item_count:2,relation_count:0,shards:[{}]}),runId='qa-reviewed-df-test';
 const journal={schema:'curriculos/receipt-intent-v4',run_id:runId,publication,plan_json,plan_sha256:createHash('sha256').update(plan_json).digest('hex')};
 const observed={sha256:digest,manifest:{id:publication,format:'curriculos-abertos/sharded-v1',item_count:2,source_count:2,relation_count:0,parts:[{}]}};
 assert.equal(validateReviewedDfWorkerResult(result,journal,runId,observed),result);
 for(const bad of [
  {...result,publication:'ca-invalid'},
  {...result,validation:{}},
  {...result,validation:{...result.validation,publication:'ca-'+'3'.repeat(20)}},
  {...result,validation:{...result.validation,artifact_sha256:'4'.repeat(64)}},
  {...result,validation:{...result.validation,artifact:'data/bundles/other.manifest.json'}},
  {...result,validation:{...result.validation,item_count:-1}},
  {...result,validation:{...result.validation,item_count:3}},
  {...result,validation:{...result.validation,source_count:3}},
  {...result,validation:{...result.validation,relation_count:1}},
  {...result,validation:{...result.validation,parts:2}},
  {...result,preservation:{status:'verified',target:'df-cm-ei-2018'}},
  {...result,preservation:{status:'not_yet_proven_in_successor',target:'other'}},
 ])assert.throws(()=>validateReviewedDfWorkerResult(bad,journal,runId,observed));
 for(const bad of [{...journal,run_id:'other'}, {...journal,publication:'ca-'+'4'.repeat(20)}, {...journal,plan_sha256:'0'.repeat(64)}, {...journal,plan_json:'{}',plan_sha256:createHash('sha256').update('{}').digest('hex')}])
  assert.throws(()=>validateReviewedDfWorkerResult(result,bad,runId,observed));
 assert.throws(()=>validateReviewedDfWorkerResult(result,journal,runId,{...observed,sha256:'9'.repeat(64)}));
 const wrongCounts=JSON.stringify({publication,manifest_path:result.validation.artifact,item_count:3,relation_count:0,shards:[{}]});
 assert.throws(()=>validateReviewedDfWorkerResult(result,{...journal,plan_json:wrongCounts,plan_sha256:createHash('sha256').update(wrongCounts).digest('hex')},runId,observed));
});
