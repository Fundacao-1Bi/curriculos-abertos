import {test} from 'node:test';
import assert from 'node:assert/strict';
import {assertManagedCandidateBinding} from '../src/domain/ingestion-update';
import type {ShardedManifest} from '../src/domain/shards';
import {assertManagedQaOutputMount,qaManagedIngestionHooks} from '../scripts/qa-managed-ingestion-update';
import type {DockerContainer,QaRun} from '../scripts/qa-executor';

test('managed candidate binding requires exact base, receipt and sorted target IDs',()=>{
 const input={base_publication:'base',base_artifact_sha256:'a'.repeat(64),raw_artifact_sha256:'b'.repeat(64),target_source_ids:['TO','BR']};
 const scope={mode:'base-plus-source-update',base_publication:'base',base_artifact_sha256:input.base_artifact_sha256,raw_artifact_sha256:input.raw_artifact_sha256,target_source_ids:['BR','TO']};
 const header={publication_kind:'global_source_update_candidate',parent_publication:'base',national_release_ready:false};
 const manifest={...header,update_scope:scope} as unknown as ShardedManifest;
 assert.doesNotThrow(()=>assertManagedCandidateBinding(input,manifest));
 for(const mutation of [{mode:'other'},{base_publication:'other'},{base_artifact_sha256:'c'.repeat(64)},{raw_artifact_sha256:'c'.repeat(64)},{target_source_ids:['TO','BR']},{target_source_ids:['TO']}]){
  assert.throws(()=>assertManagedCandidateBinding(input,{...header,update_scope:{...scope,...mutation}} as unknown as ShardedManifest),/não corresponde/);
 }
 for(const mutation of [{publication_kind:'source_update_receipt'},{parent_publication:'other'},{national_release_ready:true},{national_release_ready:undefined}])assert.throws(()=>assertManagedCandidateBinding(input,{...header,...mutation,update_scope:scope} as unknown as ShardedManifest),/não corresponde/);
});

test('managed hooks cannot be created without an active QA executor',()=>{
 assert.throws(()=>qaManagedIngestionHooks({} as QaRun,'data/bundles','default'),/common executor/);
});

test('managed output must be the same bind visible to app and worker',()=>{
 const root=process.cwd(),project='curriculos-abertos-clean-test';
 const container=(service:string,source:string,rw:boolean):DockerContainer=>({Id:service,Name:service,State:{Running:true},Config:{Labels:{'com.docker.compose.project':project,'com.docker.compose.service':service}},Mounts:[{Type:'bind',Source:source,Destination:'/app/data/bundles',RW:rw}],NetworkSettings:{}});
 const valid=[container('app',root,false),container('worker',root,true)];
 assert.doesNotThrow(()=>assertManagedQaOutputMount(valid,project,root));
 assert.throws(()=>assertManagedQaOutputMount([valid[0],container('worker',resolveOther(),true)],project,root),/bundle bind differs/);
 assert.throws(()=>assertManagedQaOutputMount([valid[0],container('worker',root,false)],project,root),/read-only/);
 assert.throws(()=>assertManagedQaOutputMount([valid[0]],project,root),/not uniquely identified/);
});
function resolveOther(){return '/';}
