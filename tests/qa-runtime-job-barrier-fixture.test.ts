import test from 'node:test';
import assert from 'node:assert/strict';
import {runJobBarrierFixture,validateJobBarrierFixtureOptions,STOPPED_FIXTURE_INSPECT_FORMAT} from '../scripts/qa-runtime-job-barrier-fixture';
const IMAGE='sha256:8cd540d6ac172b5f392d9c70e67dad05b54074f75a144bb32e0f4f36793ac777';
const projects=[{name:'curriculos-abertos-clean-20261101045455-a3f8cd',identity_sha256:'1'.repeat(64)},
 {name:'curriculos-abertos-clean-20261101183837-3cdaa4',identity_sha256:'2'.repeat(64)}];
test('stopped-container inspection passes literal Go template quotes',()=>{
 assert.equal(STOPPED_FIXTURE_INSPECT_FORMAT,'{{.Id}}|{{index .Config.Labels "org.curriculos-abertos.qa-run"}}|{{.State.Running}}');
 assert.equal(STOPPED_FIXTURE_INSPECT_FORMAT.includes('\\\\'),false);
});
test('fixture admission requires exactly reviewed QAs and the pinned local image',()=>{
 validateJobBarrierFixtureOptions({owner:'fixture reviewer',reviewedProjects:projects,reviewedImageId:IMAGE});
 assert.throws(()=>validateJobBarrierFixtureOptions({owner:'',reviewedProjects:projects,reviewedImageId:IMAGE}));
 assert.throws(()=>validateJobBarrierFixtureOptions({owner:'x',reviewedProjects:[projects[0],projects[0]],reviewedImageId:IMAGE}));
 assert.throws(()=>validateJobBarrierFixtureOptions({owner:'x',reviewedProjects:[projects[0],{...projects[1],name:'curriculos-abertos'}],reviewedImageId:IMAGE}));
 assert.throws(()=>validateJobBarrierFixtureOptions({owner:'x',reviewedProjects:projects,reviewedImageId:'sha256:'+'f'.repeat(64)}));
 assert.throws(()=>validateJobBarrierFixtureOptions({owner:'x',reviewedProjects:[projects[0],{...projects[1],identity_sha256:'bad'}],reviewedImageId:IMAGE}));
});

test('fixture refuses an external admin server before executor admission',async()=>{
 let entered=false;const executor={run:async()=>{entered=true;throw Error('unexpected admission');}};
 const previous=process.env.TEST_DATABASE_ADMIN_URL;
 try{process.env.TEST_DATABASE_ADMIN_URL='forbidden';await assert.rejects(runJobBarrierFixture({owner:'fixture',reviewedProjects:projects,reviewedImageId:IMAGE},executor as never),/existing administration server/);assert.equal(entered,false);}
 finally{if(previous===undefined)delete process.env.TEST_DATABASE_ADMIN_URL;else process.env.TEST_DATABASE_ADMIN_URL=previous;}
});
