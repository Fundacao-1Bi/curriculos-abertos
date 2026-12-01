import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdirSync,mkdtempSync,realpathSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {QaExecutor,hostReceiptProjectIdentities,isHostReceiptCommand,type DockerContainer,type HostReceiptVolume} from '../scripts/qa-executor';

const GiB=1024**3;
function container(project:string,id:string):DockerContainer{return {Id:id,Name:'/'+id,Image:'sha256:'+id,Created:'2026-01-01T00:00:00Z',State:{Running:true,StartedAt:'2026-01-01T00:01:00Z'},Config:{Labels:{'com.docker.compose.project':project}},Mounts:[{Type:'volume',Name:id+'-db',Source:'/docker/'+id,Destination:'/data'}],NetworkSettings:{}};}
function fixture(){
 const root=realpathSync(mkdtempSync(join(tmpdir(),'qa-host-receipt-admission-')));
 const projects=['curriculos-abertos-clean-one','curriculos-abertos-clean-two'];
 let containers=[container(projects[0],'a'),container(projects[1],'b')];
 let volumes:HostReceiptVolume[]=projects.map((project,index)=>({name:(index?'b':'a')+'-db',project,driver:'local',mountpoint:'/docker/'+(index?'b':'a'),created_at:'2026-01-01T00:00:00Z'}));
 let busy=false,probeFails=false;
 const snapshot=()=>({host_free_bytes:100*GiB,docker_free_bytes:100*GiB,projects:projectsFrom(containers)});
 const qa=new QaExecutor({root,probes:{inventory:()=>({fixture:true}),snapshot,containers:()=>structuredClone(containers),hostReceiptVolumes:()=>structuredClone(volumes),activeJobs:()=>{if(probeFails)throw Error('cannot inspect jobs');return busy?[{id:'fixture-job',status:'running'}]:[];}}});
 const expected=hostReceiptProjectIdentities(containers,volumes);
 writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-host-receipt-test',purpose:'synthetic admission test',decision:'retain for review',resources:['var/jobs']}));
 return {root,qa,expected,get containers(){return containers;},set containers(value:DockerContainer[]){containers=value;},get volumes(){return volumes;},set volumes(value:HostReceiptVolume[]){volumes=value;},set busy(value:boolean){busy=value;},set probeFails(value:boolean){probeFails=value;}};
}
function projectsFrom(rows:DockerContainer[]){const names=[...new Set(rows.map(c=>c.Config.Labels!['com.docker.compose.project']))];return names.map(name=>({name,containers:rows.filter(c=>c.Config.Labels!['com.docker.compose.project']===name).map(c=>c.Id)}));}
const options=(f:ReturnType<typeof fixture>)=>({kind:'reviewed-to',purpose:'synthetic host-only receipt',requiresDocker:true,hostReceiptProjects:f.expected});
const budget={required_free_bytes:4*GiB,reserve_bytes:2*GiB};

test('host receipt admits only the exact bytecode-free worker and runtime helper',()=>{
 const root='/workspace',run='/workspace/var/jobs/qa-reviewed-to-test',python=join(root,'var/venv-pipeline/bin/python');
 const entry=join(run,'receipt-workspace/pipeline/qa_reviewed_to_entry.py');
 const helper=join(run,'receipt-workspace/pipeline/reviewed_to_runtime_identity.py');
 assert.equal(isHostReceiptCommand(root,run,python,['-B',entry]),true);
 const mtEntry=join(run,'receipt-workspace/pipeline/qa_reviewed_mt_entry.py');
 const peEntry=join(run,'receipt-workspace/pipeline/qa_reviewed_pe_entry.py');
 assert.equal(isHostReceiptCommand(root,run,python,['-B',mtEntry],'reviewed-mt'),true);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',peEntry],'reviewed-pe'),true);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',peEntry],'reviewed-mt'),false);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',mtEntry],'reviewed-pe'),false);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',entry],'reviewed-pe'),false);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',entry],'reviewed-mt'),false);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',mtEntry],'reviewed-to'),false);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',mtEntry],'other'),false);
 assert.equal(isHostReceiptCommand(root,run,python,['-B',helper,root]),true);
 for(const [exe,args] of [
  [python,[entry]],[python,[helper,root]],[python,['-B',helper,'/other']],
  [python,['-B',join(root,'pipeline/reviewed_to_runtime_identity.py'),root]],
  [python,['-B',entry,'extra']],['python3',['-B',entry]],
 ] as Array<[string,string[]]>)assert.equal(isHostReceiptCommand(root,run,exe,args),false);
});

test('MT host scope classifies the same reviewed projects and rejects other workers',async()=>{
 const f=fixture();
 await f.qa.run({...options(f),kind:'reviewed-mt'},async run=>{
  run.reserve(budget);run.checkpoint();
  assert.equal(run.record.resources.filter(r=>r.kind==='compose-project'&&!r.owned).length,2);
  assert.throws(()=>run.registerResource({kind:'database',id:'new',owned:true,disposition:'retain'}),/cannot allocate/);
  const python=join(f.root,'var/venv-pipeline/bin/python');
  assert.throws(()=>run.commandSync(python,['-B',join(run.directory,'receipt-workspace/pipeline/qa_reviewed_to_entry.py')]),/may execute only/);
 });
});

test('MT host scope never bypasses a pending retained fixture',async()=>{
 const f=fixture(),pending=join(f.root,'var/jobs/qa-tests-pending');mkdirSync(pending,{recursive:true});
 writeFileSync(join(pending,'retention.json'),JSON.stringify({schema:'curriculos/qa-run-v1',status:'failed',children:[],resources:[{status:'retained'}]}));
 let entered=false;
 await assert.rejects(()=>f.qa.run({...options(f),kind:'reviewed-mt'},()=>{entered=true;}),/Unreconciled QA runs: qa-tests-pending/);
 assert.equal(entered,false);
});

test('MT kind cannot bypass host-only restrictions by omitting project classification',async()=>{
 const f=fixture();let entered=false;
 await assert.rejects(()=>f.qa.run({kind:'reviewed-mt',purpose:'synthetic',requiresDocker:true},()=>{entered=true;}),/requires the host-only project classification/);
 assert.equal(entered,false);
});

test('PE host-only classification is mandatory and pending runs block admission',async()=>{
 const f=fixture();let entered=false;
 console.error(`Fixture PE mantida para revisão: ${f.root}`);
 await assert.rejects(()=>f.qa.run({kind:'reviewed-pe',purpose:'synthetic',requiresDocker:true},()=>{entered=true;}),/requires the host-only project classification/);
 assert.equal(entered,false);
 await f.qa.run({...options(f),kind:'reviewed-pe'},run=>{
  run.reserve(budget);run.checkpoint();
  assert.equal(run.record.resources.filter(r=>r.kind==='compose-project'&&!r.owned).length,2);
  assert.throws(()=>run.registerResource({kind:'volume',id:'new',owned:true,disposition:'retain'}),/cannot allocate/);
  const python=join(f.root,'var/venv-pipeline/bin/python');
  assert.throws(()=>run.commandSync(python,['-B',join(run.directory,'receipt-workspace/pipeline/qa_reviewed_mt_entry.py')]),/may execute only/);
 });
 const pending=join(f.root,'var/jobs/qa-tests-pending');mkdirSync(pending,{recursive:true});
 writeFileSync(join(pending,'retention.json'),JSON.stringify({schema:'curriculos/qa-run-v1',status:'failed',children:[],resources:[{status:'retained'}]}));
 await assert.rejects(()=>f.qa.run({...options(f),kind:'reviewed-pe'},()=>{entered=true;}),/Unreconciled QA runs: qa-tests-pending/);
 assert.equal(entered,false);
});

test('RO host-only scope requires reviewed projects and never bypasses pending runs',async()=>{
 const f=fixture();let entered=false;
 console.error(`Fixture RO mantida para revisão: ${f.root}`);
 await assert.rejects(()=>f.qa.run({kind:'reviewed-ro',purpose:'synthetic',requiresDocker:true},()=>{entered=true;}),/requires the host-only project classification/);
 await f.qa.run({...options(f),kind:'reviewed-ro'},run=>{
  run.reserve(budget);run.checkpoint();
  assert.equal(run.record.resources.filter(r=>r.kind==='compose-project'&&!r.owned).length,2);
  assert.throws(()=>run.registerResource({kind:'database',id:'new',owned:true,disposition:'retain'}),/cannot allocate/);
  const python=join(f.root,'var/venv-pipeline/bin/python');
  assert.throws(()=>run.commandSync(python,['-B',join(run.directory,'receipt-workspace/pipeline/qa_reviewed_mt_entry.py')]),/may execute only/);
 });
 const pending=join(f.root,'var/jobs/qa-tests-pending');mkdirSync(pending,{recursive:true});
 writeFileSync(join(pending,'retention.json'),JSON.stringify({schema:'curriculos/qa-run-v1',status:'failed',children:[],resources:[{status:'retained'}]}));
 await assert.rejects(()=>f.qa.run({...options(f),kind:'reviewed-ro'},()=>{entered=true;}),/Unreconciled QA runs: qa-tests-pending/);
 assert.equal(entered,false);
});

test('host receipt classifies exact projects, containers and volumes and prohibits docker allocation',async()=>{
 const f=fixture();
 await f.qa.run(options(f),async run=>{
  run.reserve(budget);run.checkpoint();
  assert.equal(run.record.resources.filter(r=>r.kind==='compose-project'&&!r.owned).length,2);
  assert.equal(run.record.resources.filter(r=>r.kind==='container'&&!r.owned).length,2);
  assert.equal(run.record.resources.filter(r=>r.kind==='volume'&&!r.owned).length,2);
  assert.throws(()=>run.registerResource({kind:'volume',id:'new',owned:true,disposition:'retain'}),/cannot allocate/);
  assert.throws(()=>run.commandSync('docker',['ps']),/may execute only/);
 });
});

test('host receipt rejects identity drift, project disappearance and a third project',async()=>{
 for(const change of ['mount','state','restart','volume','volume-recreate','disappear','third','orphan-volume'] as const){
  const f=fixture();
  await assert.rejects(()=>f.qa.run(options(f),async run=>{
   run.reserve(budget);
   if(change==='mount')f.containers[0].Mounts[0].Name='different-volume';
   if(change==='state')f.containers[0].State.Running=false;
   if(change==='restart')f.containers[0].State.StartedAt='2026-01-02T00:01:00Z';
   if(change==='volume')f.volumes[0].mountpoint='/different';
   if(change==='volume-recreate')f.volumes[0].created_at='2026-01-02T00:00:00Z';
   if(change==='disappear')f.containers=f.containers.slice(0,1);
   if(change==='third')f.containers=[...f.containers,container('curriculos-abertos-clean-three','c')];
   if(change==='orphan-volume')f.volumes=[...f.volumes,{name:'c-db',project:'curriculos-abertos-clean-three',driver:'local',mountpoint:'/docker/c',created_at:'2026-01-01T00:00:00Z'}];
   run.checkpoint();
  }),/identities changed|project set changed|volume not found|Incomplete retained QA identity/);
 }
});

test('host scope rejects wrong kind or unreviewed identity before allocating',async()=>{
 const f=fixture();
 await assert.rejects(()=>f.qa.run({...options(f),kind:'tests'},async()=>{}),/restricted/);
 const altered=structuredClone(f.expected);altered[0].identity_sha256='0'.repeat(64);
 await assert.rejects(()=>f.qa.run({...options(f),hostReceiptProjects:altered},async()=>{}),/changed before/);
});

test('host receipt refuses active jobs at admission and jobs or failed inspection at checkpoints',async()=>{
 const atStart=fixture();atStart.busy=true;
 await assert.rejects(()=>atStart.qa.run(options(atStart),async()=>{}),/queued or running/);
 for(const failure of ['job','probe'] as const){
  const f=fixture();
  await assert.rejects(()=>f.qa.run(options(f),async run=>{
   run.reserve(budget);if(failure==='job')f.busy=true;else f.probeFails=true;run.checkpoint();
  }),/queued or running|cannot inspect jobs/);
 }
});

test('monitored test admission requires exact reviewed identities and refuses busy QAs',async()=>{
 const makeOptions=(f:ReturnType<typeof fixture>)=>({kind:'tests',purpose:'synthetic monitored fixture',requiresDocker:true,acceptanceScope:'ACE-01/SP' as const,retainExistingProjects:f.expected.map(p=>p.name),monitoredTestQaProjects:f.expected});
 const badScope=fixture();
 await assert.rejects(()=>badScope.qa.run({...makeOptions(badScope),kind:'production'},async()=>{}),/restricted to tests/);
 const drift=fixture();const altered=structuredClone(drift.expected);altered[0].identity_sha256='0'.repeat(64);
 await assert.rejects(()=>drift.qa.run({...makeOptions(drift),monitoredTestQaProjects:altered},async()=>{}),/identities changed before fixture/);
 const busy=fixture();busy.busy=true;
 await assert.rejects(()=>busy.qa.run(makeOptions(busy),async()=>{}),/queued or running jobs/);
 for(const failure of ['identity','job','probe'] as const){
  const f=fixture();
  await assert.rejects(()=>f.qa.run(makeOptions(f),async run=>{
   run.reserve(budget);
   if(failure==='identity')f.containers[0].State.StartedAt='2026-01-02T00:00:00Z';
   if(failure==='job')f.busy=true;
   if(failure==='probe')f.probeFails=true;
   run.checkpoint();
  }),/identities changed during fixture|queued or running jobs|cannot inspect jobs/);
 }
});

test('job barrier fixture has its own restricted monitored scope',async()=>{
 const optionsFor=(f:ReturnType<typeof fixture>)=>({kind:'tests',purpose:'isolated synthetic barrier fixture',requiresDocker:true,acceptanceScope:'job-barrier-fixture' as const,retainExistingProjects:f.expected.map(p=>p.name),monitoredTestQaProjects:f.expected});
 const f=fixture();
 await f.qa.run(optionsFor(f),async run=>{
  run.reserve({required_free_bytes:23*GiB,reserve_bytes:20*GiB});
  const classified=run.record.resources.filter(r=>r.kind==='compose-project'&&!r.owned);
  assert.equal(classified.length,2);
  assert.ok(classified.every(r=>r.metadata?.role==='preexisting QA project retained during isolated barrier fixture'));
  assert.throws(()=>run.registerResource({kind:'compose-project',id:'new',owned:true,disposition:'retain'}),/cannot allocate/);
  assert.throws(()=>run.registerResource({kind:'database',id:'elsewhere',owned:true,disposition:'retain'}),/cannot allocate/);
  assert.throws(()=>run.registerResource({kind:'container',id:'external',owned:true,disposition:'retain'}),/not isolated/);
  run.checkpoint();
 });
 const wrong=fixture();await assert.rejects(()=>wrong.qa.run({...optionsFor(wrong),kind:'production'},async()=>{}),/restricted to tests/);
 const missing=fixture();await assert.rejects(()=>missing.qa.run({...optionsFor(missing),monitoredTestQaProjects:undefined},async()=>{}),/both classified and monitored/);
});
