/** SP replay dispatcher. Published candidates take a strictly read-only path. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {pathToFileURL} from 'node:url';

const candidate='ca-update-eca79f490623fc39addc954989d5e83f';
const base='ca-41c0553542d47d558786';
const artifact='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';
const overlay='a937d0e13c587bd5fe18edbe1535e2332f2d0c028e69c7f1ec8b39f6bca5827c';
const runner='var/qa-prepared-sp-candidate-runner.ts';
const runnerSha='24c240cec49a01574022e3ec40453f898c65649e83405a052c93baa877c37e8c';
const proofPath='docs/evidence/sp-prepared-candidate-qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14.json';
const historyPath='docs/evidence/sp-publication-history-b35951ba.json';
const pins:Record<string,string>={
 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json':artifact,
 'data/bundles/ca-41c0553542d47d558786.manifest.json':'23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850',
 'data/bundles/ca-6322847fcb22f153fcd1.manifest.json':'fbdc9c37556e0ce5946db2dd8d8550ad28b9b27a650d94c3cbd2a1e3c4166a41',
 'var/jobs/qa-sp-overlay-normalized-20261101t1752z/reconciliation/manifest.json':overlay,
 'var/jobs/qa-sp-acceptance-34fbb57d-57d0-4667-b60b-430680f3da70/ca-632-private-composition-closeout-v6.json':'616f301dbe1884e28862fd2602899e8e9aee468b49e32cf1845d6be5b8e4710e',
 'var/jobs/qa-sp-acceptance-9bfb4a76-46a4-4dac-afb8-678f66cc9b14/ingestion-revalidation/ca-update-eca79f490623fc39addc954989d5e83f-current-b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952.json':'df6866e707ab4319d52279fb5840e5739231f5fab9315fc8d2982e8ddeb5122a',
 [proofPath]:'b08eeb5bad9dde937f3230ebc8c8ea9bce834046249df2cdfdbe63f9c9e37664',
 [historyPath]:'43917702d733c5a4c441961735978a2337668b1bc56e0342bb7166351b3b91be'
};
const sha=(path:string)=>createHash('sha256').update(readFileSync(path)).digest('hex');
type Event={id:string;publication_id:string;previous_id:string};
type State={visibility:string;current:string;id:string;sha:string};
type Evidence={artifact:string;base:string;overlay:string;publicationEvent?:Event;rollbackEvent?:Event};

/** Evidence passed here must come from pinned artifacts and a trusted event read. */
export function classifyReplay(state:State,evidence:Evidence){
 assert.equal(state.id,candidate,'candidate mismatch');assert.equal(state.sha,artifact,'candidate artifact mismatch');
 assert.equal(evidence.artifact,artifact,'evidence artifact mismatch');assert.equal(evidence.base,base,'evidence base mismatch');assert.equal(evidence.overlay,overlay,'evidence overlay mismatch');
 if(state.visibility==='prepared'){assert.equal(state.current,base,'prepared base mismatch');return 'prepared-original-flow' as const;}
 assert.equal(state.visibility,'published','unsupported visibility');
 const publication=evidence.publicationEvent;assert.ok(publication,'publication event missing');assert.equal(publication.publication_id,candidate,'publication event candidate mismatch');assert.equal(publication.previous_id,base,'publication event base mismatch');assert.match(publication.id,/^[1-9]\d*$/,'invalid publication event id');
 if(state.current===candidate)return 'published-current-read-only' as const;
 assert.equal(state.current,base,'unexpected default');const rollback=evidence.rollbackEvent;assert.ok(rollback,'rollback event missing');
 assert.equal(rollback.previous_id,candidate,'rollback previous publication mismatch');assert.equal(rollback.publication_id,base,'rollback target mismatch');assert.match(rollback.id,/^[1-9]\d*$/,'invalid rollback event id');assert.ok(BigInt(rollback.id)>BigInt(publication.id),'rollback event precedes publication');
 return 'published-historical-read-only' as const;
}

/** The prepared callback must be the original executor-backed harness, not an API shortcut. */
export async function dispatchReplay(state:State,evidence:Evidence,callbacks:{prepared:()=>Promise<void>;published:()=>Promise<void>}){
 const result=classifyReplay(state,evidence);
 if(result==='prepared-original-flow')await callbacks.prepared();else await callbacks.published();
 return result;
}

/** A public publication must never enter the mutating prepared harness. Absence
 * only permits the harness to inspect; it does not establish prepared status. */
export function dispatchPreparedEntry(publicIds:string[],invoke:()=>void){
 assert.ok(!publicIds.includes(candidate),'candidate already public; use the read-only replay');
 invoke();
}

/** Explicit separate entry for the original harness, which re-reads DB state and checks its own executor and runtime guards. */
export function invokePreparedHarness(invoke:(path:string)=>void){
 assert.equal(sha(runner),runnerSha,'original prepared harness hash mismatch');
 invoke(runner);
}
async function main(){
 const args=process.argv.slice(2);
 if(args.length===1&&args[0]==='--run-original-prepared'){
  assert.ok(process.env.QA_STATE_PATH,'Set QA_STATE_PATH explicitly to a compatible QA state');
  const response=await fetch('http://localhost:3111/api/v1/publicacoes',{signal:AbortSignal.timeout(15000)});
  assert.equal(response.status,200,'public publication list unavailable');
  const publicList=await response.json();assert.ok(Array.isArray(publicList.data));
  const ids=publicList.data.map((item:unknown)=>{assert.ok(item&&typeof item==='object'&&'id' in item&&typeof item.id==='string','malformed public publication list');return item.id;});
  dispatchPreparedEntry(ids,()=>invokePreparedHarness(path=>{const child=spawnSync(process.execPath,['--import','tsx',path],{stdio:'inherit',env:process.env});if(child.error)throw child.error;assert.equal(child.status,0,'original prepared harness failed');}));
  return;
 }
 assert.equal(args.length,0,'usage: qa-sp-replay.ts [--run-original-prepared]');
 for(const [path,expected] of Object.entries(pins))assert.equal(sha(path),expected,`hash mismatch: ${path}`);
 const proof=JSON.parse(readFileSync(proofPath,'utf8'));
 assert.equal(proof.passed,true);assert.equal(proof.candidate,candidate);assert.equal(proof.artifact_sha256,artifact);assert.equal(proof.overlay.manifest_sha256,overlay);assert.equal(proof.validation.database_artifact_parity,true);assert.equal(proof.validation.global_update_verified,true);assert.equal(proof.validation.current_checker_revalidation.scopes_ready,23);
 const get=async(path:string)=>{const r=await fetch(`http://localhost:3111${path}`,{signal:AbortSignal.timeout(15000)});assert.equal(r.status,200);return await r.json();};
 const list=await get('/api/v1/publicacoes');const found=list.data.find((x:{id:string})=>x.id===candidate);assert.ok(found,'candidate absent from public list');assert.equal(found.artifact_manifest_sha256,artifact);assert.equal(found.is_default,list.publication===candidate);
 const state={visibility:'published',current:list.publication,id:found.id,sha:found.artifact_manifest_sha256};
 const history=JSON.parse(readFileSync(historyPath,'utf8'));
 assert.equal(history.passed,true);assert.equal(history.read_only_transaction,true);assert.equal(history.run_id,'qa-sp-history-b35951ba-bc04-48ae-be19-736d1ee3cee5');assert.equal(history.project,'curriculos-abertos-clean-20261101183837-3cdaa4');assert.equal(history.database,'curriculos_qa');assert.equal(history.base_url,'http://localhost:3111');
 assert.equal(history.snapshot.candidate.id,candidate);assert.equal(history.snapshot.candidate.sha256,artifact);assert.equal(history.snapshot.candidate.status,'published');assert.equal(history.snapshot.base.id,base);assert.equal(history.snapshot.published_event.id,proof.publication_event.id);
 const evidence:Evidence={artifact,base,overlay,publicationEvent:history.snapshot.published_event,rollbackEvent:history.snapshot.return_event};
 const result=await dispatchReplay(state,evidence,{prepared:async()=>{throw new Error('public response cannot authorize prepared flow');},published:async()=>{const ufs=await get(`/api/v1/ufs?publication=${candidate}`);assert.equal(ufs.publication,candidate);const sp=ufs.data.find((x:{uf:string})=>x.uf==='SP');assert.equal(sp?.ready,true);assert.equal(sp?.item_count,9071);assert.equal(sp?.source_count,5);const after=await get('/api/v1/publicacoes');assert.equal(after.publication,list.publication,'default changed during verification');}});
 console.log(JSON.stringify({result,candidate,default_publication:list.publication,artifact_sha256:artifact,history_evidence:historyPath,publication_event:history.snapshot.published_event,return_event:history.snapshot.return_event,rollback_action_verified:history.rollback_action_verified,qualification:'The return event is confirmed; the historical receipt did not establish which administrative action caused it. No new transition.',mutations:false},null,2));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)main().catch(e=>{console.error(e);process.exitCode=1;});
