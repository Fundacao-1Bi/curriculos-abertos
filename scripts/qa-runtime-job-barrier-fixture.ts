/** Dedicated synthetic PostgreSQL fixture for qa-runtime-job-barrier.
 * No CLI. A caller must review exact preexisting QA project identities and
 * image identity, then invoke this under the common executor. Never points at an
 * existing database: the database is created only by a fresh owned container.
 */
import assert from 'node:assert/strict';
import {randomBytes} from 'node:crypto';
import {QaExecutor,hostReceiptProjectIdentities,type HostReceiptProject} from './qa-executor';
import {sourceTreeHash} from './release-check';
import {barrierDependencyHash,nodeExecutableIdentity} from './qa-runtime-code-identity';
import {jobBarrierIdentity} from './qa-runtime-job-barrier';
import {watchdogBarrierTransport} from './qa-runtime-job-barrier-adapter';

const GIB=1024**3;
const PROJECTS=['curriculos-abertos-clean-20261101045455-a3f8cd','curriculos-abertos-clean-20261101183837-3cdaa4'].sort();
const IMAGE='sha256:8cd540d6ac172b5f392d9c70e67dad05b54074f75a144bb32e0f4f36793ac777';
export const STOPPED_FIXTURE_INSPECT_FORMAT='{{.Id}}|{{index .Config.Labels "org.curriculos-abertos.qa-run"}}|{{.State.Running}}';
export type JobBarrierFixtureOptions={owner:string;reviewedProjects:HostReceiptProject[];reviewedImageId:string};
export function validateJobBarrierFixtureOptions(options:JobBarrierFixtureOptions){
 assert.ok(typeof options.owner==='string'&&options.owner.trim(),'Fixture owner required');
 assert.equal(options.reviewedImageId,IMAGE,'The separately reviewed fixture image ID is required');
 assert.deepEqual(options.reviewedProjects.map(p=>p.name).sort(),PROJECTS,'Exactly the two reviewed preexisting QAs are required');
 assert.ok(options.reviewedProjects.every(p=>/^[a-f0-9]{64}$/.test(p.identity_sha256)),'Invalid reviewed QA identity');
}
/** A real DB test, never an implicit side effect of importing this module. */
export async function runJobBarrierFixture(options:JobBarrierFixtureOptions,executor=new QaExecutor()){
 validateJobBarrierFixtureOptions(options);
 assert.ok(!process.env.TEST_DATABASE_ADMIN_URL,'An existing administration server cannot be used for this fixture');
 // Allocation is possible only through QaExecutor admission below.  This
 // module has no automatic CLI and requires reviewed identities from its caller.
 const suffix=randomBytes(6).toString('hex'),name=`ca-tests-${suffix}`,volume=`ca-tests-data-${suffix}`,password=randomBytes(32).toString('hex');
 return executor.run({kind:'tests',purpose:'Test durable job barrier in a separate synthetic PostgreSQL fixture',owner:options.owner,
  requiresDocker:true,acceptanceScope:'job-barrier-fixture',retainExistingProjects:PROJECTS,monitoredTestQaProjects:options.reviewedProjects,
  inputs:{fixture_image_id:options.reviewedImageId,reviewed_qa_identities:JSON.stringify(options.reviewedProjects)}},async qa=>{
  const reviewed=[...options.reviewedProjects].sort((a,b)=>a.name.localeCompare(b.name));
  const checkQa=()=>{
   const actual=hostReceiptProjectIdentities(qa.executor.probes.containers(),qa.executor.probes.hostReceiptVolumes(PROJECTS));
   assert.deepEqual(actual,reviewed,'Preexisting QA identity changed');
   for(const p of PROJECTS)assert.equal(qa.executor.probes.activeJobs(p).length,0,'QA has queued or running jobs');
  };
  checkQa();qa.reserve({stage:'isolated-job-barrier-fixture',required_free_bytes:23*GIB,reserve_bytes:20*GIB});
  const raw=String(qa.commandSync('docker',['image','inspect',options.reviewedImageId,'--format','{{.Id}}|{{json .Config.Volumes}}'],{timeout:60000})).trim();
  const sep=raw.indexOf('|');assert.equal(raw.slice(0,sep),IMAGE);const declared=JSON.parse(raw.slice(sep+1)) as Record<string,unknown>|null;
  assert.ok(Object.keys(declared??{}).every(p=>p==='/var/lib/postgresql/data'),'Image declares another unmanaged volume');
  assert.equal(String(qa.commandSync('docker',['ps','-a','--filter',`name=^/${name}$`,'--format','{{.ID}}'])).trim(),'','Fixture container exists');
  assert.equal(String(qa.commandSync('docker',['volume','ls','-q','--filter',`name=^${volume}$`])).trim(),'','Fixture volume exists');
  const vr=qa.registerResource({kind:'volume',id:volume,owned:true,disposition:'disposable',metadata:{fixture:true,ownership_marker:qa.record.id}});
  const cr=qa.registerResource({kind:'container',id:name,owned:true,disposition:'disposable',metadata:{fixture:true,ownership_marker:qa.record.id,image_id:IMAGE,data_volume:volume}});
  let containerId:string|undefined,volumeCreatedAt:string|undefined;let testsPassed=false;
  try{
   assert.equal(String(qa.commandSync('docker',['volume','create','--driver','local','--label',`org.curriculos-abertos.qa-run=${qa.record.id}`,volume])).trim(),volume);
   qa.markResource(vr,'created');
   const vp=String(qa.commandSync('docker',['volume','inspect',volume,'--format','{{.Name}}|{{.Driver}}|{{.CreatedAt}}|{{index .Labels "org.curriculos-abertos.qa-run"}}'])).trim().split('|');
   assert.equal(vp.length,4);assert.equal(vp[0],volume);assert.equal(vp[1],'local');assert.ok(vp[2]);assert.equal(vp[3],qa.record.id);volumeCreatedAt=vp[2];qa.markResource(vr,'created',{created_at:volumeCreatedAt});
   const out=qa.commandSync('docker',['run','-d','--pull=never','--name',name,'--mount',`type=volume,source=${volume},target=/var/lib/postgresql/data`,
    '--memory','1g','--cpus','2','--pids-limit','128','--label',`org.curriculos-abertos.qa-run=${qa.record.id}`,'-p','127.0.0.1::5432',
    '-e','POSTGRES_USER=curriculos_qa','-e','POSTGRES_DB=curriculos_qa','-e','POSTGRES_PASSWORD',IMAGE],{env:{POSTGRES_PASSWORD:password},timeout:120000});
   containerId=String(out).trim();assert.match(containerId,/^[a-f0-9]{64}$/);qa.markResource(cr,'created',{container_id:containerId});
   const inspect=JSON.parse(String(qa.commandSync('docker',['inspect',containerId]))) as Array<{Id:string;Config:{Labels:Record<string,string>};Mounts:Array<{Type:string;Name?:string;Destination:string}>;NetworkSettings:{Ports:Record<string,Array<{HostIp:string;HostPort:string}>|null>}}>;
   assert.equal(inspect.length,1);assert.equal(inspect[0].Id,containerId);assert.equal(inspect[0].Config.Labels['org.curriculos-abertos.qa-run'],qa.record.id);
   assert.ok(inspect[0].Mounts.some(m=>m.Type==='volume'&&m.Name===volume&&m.Destination==='/var/lib/postgresql/data'));
   const ports=inspect[0].NetworkSettings.Ports['5432/tcp'];assert.equal(ports?.length,1);assert.equal(ports?.[0].HostIp,'127.0.0.1');assert.match(ports![0].HostPort,/^[0-9]+$/);
   const port=Number(ports![0].HostPort);assert.ok(port>0&&port<=65535);
   // Wait only for the owned fixture; watchdog monitors disk and retained QA
   // jobs while the shell runs. A timeout retains the fixture for review.
   qa.commandSync('docker',['exec',containerId,'sh','-c',
    'i=0; until pg_isready -q -U curriculos_qa -d curriculos_qa; do i=$((i+1)); [ "$i" -lt 40 ] || exit 1; sleep 0.25; done'],{timeout:30000});
   const cluster=String(qa.commandSync('docker',['exec',containerId,'psql','-U','curriculos_qa','-d','curriculos_qa','-At','-v','ON_ERROR_STOP=1','-c','SELECT system_identifier::text FROM pg_control_system()'],{timeout:60000})).trim();
   assert.match(cluster,/^[0-9]+$/);checkQa();
   const barrierResource=qa.registerResource({kind:'qa-runtime-quiescence',id:`fixture/${qa.record.id}`,owned:true,disposition:'retain',metadata:{fixture:true,cluster_id:cluster,container_id:containerId}});
   const report=String(qa.commandSync(process.execPath,['--import','tsx','scripts/qa-runtime-job-barrier-fixture-child.ts'],{
    timeout:120000,env:{...qa.childEnvironment(),QA_BARRIER_FIXTURE_CONTAINER:containerId,QA_BARRIER_FIXTURE_VOLUME:volume,
     QA_BARRIER_FIXTURE_PORT:String(port),QA_BARRIER_FIXTURE_PASSWORD:password,QA_BARRIER_FIXTURE_CLUSTER:cluster,QA_BARRIER_FIXTURE_RESOURCE:barrierResource},
   }));
   const result=JSON.parse(report) as {passed?:boolean;released?:boolean;cluster_id?:string};
   assert.equal(result.passed,true);assert.equal(result.released,true);assert.equal(result.cluster_id,cluster);
   // Child proved trigger/function absence. A crash before this mark leaves the
   // pre-registered barrier unresolved and generic reconciliation refuses it.
   qa.markResource(barrierResource,'retained',{released:true});checkQa();
   // Exercise the actual refresh transport, not a replacement: it is allowed
   // to target only this run's owned fixture container in this tests scope.
   const oids=String(qa.commandSync('docker',['exec',containerId,'psql','-U','curriculos_qa','-d','curriculos_qa','-At','-v','ON_ERROR_STOP=1','-c',"SELECT (SELECT oid::text FROM pg_database WHERE datname=current_database()) || '|' || 'public.jobs'::regclass::oid::text"],{timeout:60000})).trim().split('|');
   assert.equal(oids.length,2);assert.ok(oids.every(v=>/^[0-9]+$/.test(v)));
   const node=nodeExecutableIdentity(),project=`fixture/${qa.record.id}`;
   qa.setInputs({project,db_cluster_id:cluster,database_container_id:containerId,database_port:port,reviewed_source_tree_sha256:sourceTreeHash(executor.root),runtime_dependencies_sha256:barrierDependencyHash(executor.root),node_executable:node.path,node_executable_sha256:node.sha256});
   const identity=jobBarrierIdentity(`qa-sp-runtime-refresh-${qa.record.id.slice(-36)}`,cluster,oids[0],oids[1]);
   const transportResource=qa.registerResource({kind:'qa-runtime-quiescence',id:`transport/${qa.record.id}`,project,owned:true,disposition:'retain',metadata:{fixture:true,cluster_id:cluster,database_oid:oids[0],jobs_oid:oids[1],barrier_identity:identity.marker,function_name:identity.functionName,trigger_name:identity.triggerName}});
   const transport=watchdogBarrierTransport(password);
   await transport(qa,'acquire',identity);qa.markResource(transportResource,'created');
   await transport(qa,'verify',identity);await transport(qa,'release',identity);await transport(qa,'verify-absent',identity);
   qa.markResource(transportResource,'retained',{released:true});
   qa.recordReport('runtime-barrier-transport-fixture',{passed:true,scope:'owned synthetic database',operations:['acquire','verify','release','verify-absent'],cluster_id:cluster,database_oid:oids[0],jobs_oid:oids[1],limitations:['Does not freeze non-jobs tables','Not national QA acceptance']});
   qa.recordReport('runtime-job-barrier-fixture',result);
   testsPassed=true;
  }finally{
   if(testsPassed&&containerId&&volumeCreatedAt){
    await qa.guardCleanup([cr],()=>{
     const proof=String(qa.commandSync('docker',['inspect',containerId!,'--format','{{.Id}}|{{index .Config.Labels "org.curriculos-abertos.qa-run"}}'])).trim();
     assert.equal(proof,`${containerId}|${qa.record.id}`);qa.commandSync('docker',['stop',containerId!],{timeout:60000});
     const stopped=String(qa.commandSync('docker',['inspect',containerId!,'--format',STOPPED_FIXTURE_INSPECT_FORMAT])).trim();
     assert.equal(stopped,`${containerId}|${qa.record.id}|false`,'Stopped fixture identity changed');qa.commandSync('docker',['rm',containerId!]);
     assert.equal(String(qa.commandSync('docker',['ps','-aq','--no-trunc','--filter',`id=${containerId}`])).trim(),'','Owned fixture container remains');
    });
    await qa.guardCleanup([vr],()=>{
     const proof=String(qa.commandSync('docker',['volume','inspect',volume,'--format','{{.Name}}|{{.Driver}}|{{.CreatedAt}}|{{index .Labels "org.curriculos-abertos.qa-run"}}'])).trim();
     assert.equal(proof,[volume,'local',volumeCreatedAt,qa.record.id].join('|'));qa.commandSync('docker',['volume','rm',volume]);
    });
   }else{
    if(containerId)qa.markResource(cr,'retained',{reason:'Fixture failed; preserve for review'});
    if(volumeCreatedAt)qa.markResource(vr,'retained',{reason:'Fixture failed; preserve for review'});
   }
  }
 });
}
