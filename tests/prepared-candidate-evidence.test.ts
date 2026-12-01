import {test} from 'node:test';
import assert from 'node:assert/strict';
import {UFS} from '../src/shared/contracts';
import {assertPreparedRawSourceUpdateManifest,parsePreparedCandidateEvidence,rawArtifactPublicationMatches} from '../src/admin/prepared-candidate-evidence';

const publication='prepared-fixture';
const targets=['sp-curriculo-eief-isbn','sp-curriculo-em-isbn'].sort();
type FixtureReceipt={
 schema_version:number;actor_type:string;acceptance_scope:string;overlay_manifest_sha256:string;
 base:{publication:string;sha256:string;default_before:string};
 raw_receipt:{publication:string;sha256:string;target_source_ids:string[]};
 candidate:{publication:string;manifest_path:string;artifact_sha256:string;checker_path:string;checker_report_sha256:string;checker_input_bundle_sha256:string;visibility:string;default_after:string;item_count:number;source_count:number;relation_count:number};
 sp:{coverage_ready:boolean;scope_count:number;ready_scopes:number};
 national_gate:{passed:boolean;unrelated_pending_ufs:string[]};
 global_preservation:{mode:string;base_publication:string;candidate_publication:string;target_source_ids:string[];reconciliation_overlay:{root:string;manifest_sha256:string;receipt_sha256:Record<string,string>}};
};
const receipt=():FixtureReceipt=>({
 schema_version:1,actor_type:'automated',acceptance_scope:'ACE-01/SP private source-update composition',
 base:{publication:'base-fixture',sha256:'a'.repeat(64),default_before:'base-fixture'},
 raw_receipt:{publication:'raw-fixture',sha256:'b'.repeat(64),target_source_ids:targets},
 overlay_manifest_sha256:'c'.repeat(64),
 candidate:{publication,manifest_path:'data/bundles/prepared-fixture/snapshot.manifest.json',artifact_sha256:'d'.repeat(64),checker_path:'var/ingestion-revalidation/prepared-fixture.json',checker_report_sha256:'e'.repeat(64),checker_input_bundle_sha256:'f'.repeat(64),visibility:'prepared',default_after:'base-fixture',item_count:10,source_count:2,relation_count:1},
 sp:{coverage_ready:true,scope_count:3,ready_scopes:3},
 national_gate:{passed:false,unrelated_pending_ufs:Object.keys(UFS).filter(uf=>uf!=='SP').sort()},
 global_preservation:{mode:'base-plus-source-update',base_publication:'base-fixture',candidate_publication:publication,target_source_ids:targets,reconciliation_overlay:{root:'var/candidate-reconciliation',manifest_sha256:'c'.repeat(64),receipt_sha256:Object.fromEntries(targets.map((id,index)=>[id,index?'2'.repeat(64):'1'.repeat(64)]))}}
});

test('prepared artifact receipt binds a private SP candidate and leaves national gate closed',()=>{
 const parsed=parsePreparedCandidateEvidence(receipt(),publication);
 assert.deepEqual(parsed.target_source_ids,targets);assert.equal(parsed.scope_count,3);assert.equal(parsed.publication,publication);
});

test('filesystem-only RAW receipt is valid while any persisted RAW publication must match both artifact hashes',()=>{
 const expected='a'.repeat(64);
 assert.equal(rawArtifactPublicationMatches(undefined,expected),false);
 assert.equal(rawArtifactPublicationMatches({sha256:expected,artifact_manifest_sha256:expected},expected),true);
 assert.equal(rawArtifactPublicationMatches({sha256:'b'.repeat(64),artifact_manifest_sha256:expected},expected),false);
 assert.equal(rawArtifactPublicationMatches({sha256:expected,artifact_manifest_sha256:'c'.repeat(64)},expected),false);
});

test('prepared RAW source-update accepts pinned BR context and target-only replacement',()=>{
 const targetSources=targets.map(id=>({id,uf:'SP',mandatory:true,artifact_sha256:id==='sp-curriculo-eief-isbn'?'1'.repeat(64):'2'.repeat(64)}));
 const contextSources=[{id:'br-bncc-2018',uf:'BR',mandatory:true,artifact_sha256:'3'.repeat(64)}];
 const base={id:'base-fixture',sources:[...contextSources,{id:'another-uf-source',uf:'RJ',mandatory:true,artifact_sha256:'4'.repeat(64)}]};
 const raw={id:'raw-fixture',publication_kind:'source_update_receipt',base_publication:'base-fixture',context_publication:'base-fixture',base_artifact_sha256:'a'.repeat(64),base_publication_sha256:'a'.repeat(64),target_source_ids:targets,context_source_ids:['br-bncc-2018'],sources:[...targetSources,...contextSources]};
 const candidate={sources:[...targetSources,{...contextSources[0]},{id:'another-uf-source',uf:'RJ',mandatory:true,artifact_sha256:'4'.repeat(64)}]};
 const pin={raw_publication:'raw-fixture',base_publication:'base-fixture',base_sha256:'a'.repeat(64),target_source_ids:targets};
 assert.deepEqual(assertPreparedRawSourceUpdateManifest(raw,base,candidate,pin),{target_source_ids:targets,context_source_ids:['br-bncc-2018']});
});

test('prepared RAW source-update rejects unpinned, missing, or changed context and target inventories',()=>{
 const targetSources=targets.map(id=>({id,uf:'SP',mandatory:true,artifact_sha256:id==='sp-curriculo-eief-isbn'?'1'.repeat(64):'2'.repeat(64)}));
 const contextSource={id:'br-bncc-2018',uf:'BR',mandatory:true,artifact_sha256:'3'.repeat(64)};
 const base={id:'base-fixture',sources:[contextSource,{id:'another-uf-source',uf:'RJ',mandatory:true,artifact_sha256:'4'.repeat(64)}]};
 const raw=()=>({id:'raw-fixture',publication_kind:'source_update_receipt',base_publication:'base-fixture',context_publication:'base-fixture',base_artifact_sha256:'a'.repeat(64),base_publication_sha256:'a'.repeat(64),target_source_ids:[...targets],context_source_ids:['br-bncc-2018'],sources:[...targetSources,{...contextSource}]});
 const candidate={sources:[...targetSources,{...contextSource},{id:'another-uf-source',uf:'RJ',mandatory:true,artifact_sha256:'4'.repeat(64)}]};
 const pin={raw_publication:'raw-fixture',base_publication:'base-fixture',base_sha256:'a'.repeat(64),target_source_ids:targets};
 const mutations=[
  (value:ReturnType<typeof raw>)=>{value.target_source_ids.pop();},
  (value:ReturnType<typeof raw>)=>{value.sources.pop();},
  (value:ReturnType<typeof raw>)=>{value.sources.push({id:'unrelated',uf:'RJ',mandatory:true,artifact_sha256:'8'.repeat(64)});},
  (value:ReturnType<typeof raw>)=>{value.context_source_ids.push('another-uf-source');},
  (value:ReturnType<typeof raw>)=>{value.sources[value.sources.length-1].artifact_sha256='9'.repeat(64);},
  (value:ReturnType<typeof raw>)=>{value.base_publication_sha256='9'.repeat(64);}
 ];
 for(const mutate of mutations){const value=raw();mutate(value);assert.throws(()=>assertPreparedRawSourceUpdateManifest(value,base,candidate,pin));}
 const changedCandidate={sources:candidate.sources.map(source=>source.id===targets[0]?{...source,artifact_sha256:'9'.repeat(64)}:source)};
 assert.throws(()=>assertPreparedRawSourceUpdateManifest(raw(),base,changedCandidate,pin));
});

test('prepared artifact evidence rejects readiness claims without the exact SP denominator and pinned national state',()=>{
 const mutations=[
  (value:FixtureReceipt)=>{value.candidate.artifact_sha256='not-a-sha256';},
  (value:FixtureReceipt)=>{value.candidate.visibility='published';},
  (value:FixtureReceipt)=>{value.sp.ready_scopes=2;},
  (value:FixtureReceipt)=>{value.national_gate.passed=true;},
  (value:FixtureReceipt)=>{value.national_gate.unrelated_pending_ufs.pop();},
  (value:FixtureReceipt)=>{value.global_preservation.target_source_ids.pop();},
  (value:FixtureReceipt)=>{value.global_preservation.reconciliation_overlay.receipt_sha256[targets[0]]='invalid';},
  (value:FixtureReceipt)=>{value.raw_receipt.target_source_ids.push(targets[0]);}
 ];
 for(const mutate of mutations){const value=receipt();mutate(value);assert.throws(()=>parsePreparedCandidateEvidence(value,publication));}
 assert.throws(()=>parsePreparedCandidateEvidence(receipt(),'another-publication'));
});
