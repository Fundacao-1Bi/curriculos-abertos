/** Executor entry for one pinned, private SE EM source-update receipt. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {QaExecutor,type QaRun} from './qa-executor';

const GIB=1024**3;
const BASE_PATH='data/bundles/fgb-source-binding-20261116-r1/snapshot.manifest.json';
const PACKAGE_PATH='var/jobs/luna-se-20261109T185210Z-r4/reviews/se-em-source-delta-accumulator-partial-v9-mat-selector-completed-detached.json';
const REVIEW_PATH='var/jobs/luna-se-20261109T185210Z-r4/reviews/se-em-source-delta-accumulator-partial-v9-mat-selector-completed-detached-independent-review-v1.json';
const PINNED:Record<string,[string,string]>={
 [BASE_PATH]:['a8cf069baa289ac077d7fd5542ee22d189997ec96d7de152b883c59d60ba9147','base'],
 [PACKAGE_PATH]:['992938d51953be1157f031c7904f18b50a0a2611a31c367261abc043f8f4af84','accumulator'],
 [REVIEW_PATH]:['a2a48845284ed8e75070e4ce90e70ccbc1afe7be246e93e9f9a24712a18cc9c1','review'],
};
const PRODUCER_FILES=['receipt_producer_fingerprint.py','receipt_guarded_writer.py','receipt_claim.py','receipt_workspace.py',
 'receipt_resource_plan.py','receipt_input_snapshot.py','qa_source_receipt_worker.py','se_em_delta_receipt_producer.py',
 'qa_se_em_delta_worker.py','distribution.py','validate_artifact.py'];
const sha=(value:Buffer|string)=>createHash('sha256').update(value).digest('hex');

export function seEmReceiptEnvironment(context:Record<string,string|undefined>,home=process.env.HOME):NodeJS.ProcessEnv {
 const keys=['QA_EXECUTOR_RUN_ID','QA_EXECUTOR_TOKEN','QA_EXECUTOR_ROOT','QA_EXECUTOR_PARENT_PID'];
 assert.ok(keys.every(key=>typeof context[key]==='string'&&context[key]));
 return {NODE_ENV:'production',PATH:'/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',
  ...(home?{HOME:home}:{}),...Object.fromEntries(keys.map(key=>[key,context[key]])),
  PYTHONPATH:'',PYTHONNOUSERSITE:'1',PYTHONHOME:'',PYTHONDONTWRITEBYTECODE:'1'};
}


function producerCodeSha(root:string){
 const rows=[...PRODUCER_FILES].sort().map(name=>`${name}:${sha(readFileSync(join(root,'pipeline',name)))}\n`).join('');
 return sha(rows);
}

export async function runSeEmDeltaReceipt(owner:string,executor=new QaExecutor()){
 assert.ok(owner.trim(),'A retention owner is required');
 return executor.createIsolatedSeReceipt(owner);
}

/** Invoked only by the fixed authority inside QaExecutor. */
export async function executeSeEmDeltaReceipt(qa:QaRun){
  const executor=qa.executor;
  qa.reserve({required_free_bytes:21*GIB,reserve_bytes:20*GIB,stage:'SE EM receipt, source/context subset and guarded output'});
  const createdAt=new Date().toISOString();
  const pins:Record<string,string|number|boolean>={se_em_delta_request:'v1',se_em_created_at:createdAt,
   se_em_producer_code_sha256:producerCodeSha(executor.root)};
  for(const [path,[expected,label]] of Object.entries(PINNED)){
   assert.equal(sha(readFileSync(join(executor.root,path))),expected,`Pinned SE EM ${label} changed`);
   pins[`se_em_${label}_path`]=path;pins[`se_em_${label}_sha256`]=expected;
  }
  qa.setInputs(pins);
  qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
  const python=join(executor.root,'var/venv-pipeline/bin/python');
  const output=qa.commandSync(python,['-B',join(executor.root,'pipeline/qa_se_em_delta_worker.py')],{
   env:seEmReceiptEnvironment(qa.childEnvironment()),isolatedEnvironment:true,timeout:30*60*1000,
  });
  assert.equal(typeof output,'string');
  const result=JSON.parse(output as string) as Record<string,unknown>;
  assert.equal(typeof result.publication,'string');
  assert.match(String(result.manifest_sha256),/^[a-f0-9]{64}$/);
  assert.equal(result.national_release_ready,false);
  assert.equal((result.validation as Record<string,unknown>)?.status,'verified_integrity');
  qa.recordReport('se-em-source-receipt-result',result);
  return {runId:qa.record.id,...result};
}

// The repository's QA executor is the only real-data entry point.

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--help')console.log('Uso: node --import tsx scripts/qa-se-em-receipt-run.ts --owner RESPONSAVEL\nRetenção da falha preclaim fixa: --retain-preclaim-failure --owner RESPONSAVEL --reason MOTIVO\nProduz um recibo privado SE EM pela lease/watchdog QA, sem banco, Docker, aceite ou promoção.');
 else if(args.length===5&&args[0]==='--retain-preclaim-failure'&&args[1]==='--owner'&&args[3]==='--reason'){
  new QaExecutor().retainFailedSePreclaim(args[2],args[4]).then(result=>console.log(JSON.stringify(result))).catch(error=>{console.error(error instanceof Error?error.message:String(error));process.exitCode=1;});
 }else {
  assert.ok(args.length===2&&args[0]==='--owner'&&args[1].trim(),'Use --owner RESPONSAVEL');
  runSeEmDeltaReceipt(args[1]).then(result=>console.log(JSON.stringify(result))).catch(error=>{console.error(error instanceof Error?error.message:String(error));process.exitCode=1;});
 }
}
