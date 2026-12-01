/** Tiny real-process fixture. Never connects to Docker, PostgreSQL or HTTP. */
import {writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {spawn} from 'node:child_process';
import {QaExecutor,assertQaChildContext,hostReceiptProjectIdentities,type DockerContainer,type HostReceiptVolume} from '../../scripts/qa-executor';

const [root,mode]=process.argv.slice(2);
if(!root||!mode)throw new Error('Fixture root/mode required');
if(mode==='child'){
 try{assertQaChildContext();console.log(JSON.stringify({event:'child-accepted'}));}
 catch(error){console.error(error instanceof Error?error.message:String(error));process.exitCode=2;}
}else{
 const barrierFixture=mode==='hold-fixture-container'||mode==='hold-fixture-planned-container';
 const names=['curriculos-abertos-clean-one','curriculos-abertos-clean-two'];
 const containers:DockerContainer[]=names.map((name,i)=>({Id:`container-${i}`,Name:`/container-${i}`,Image:`image-${i}`,Created:'2026-01-01T00:00:00Z',State:{Running:true,StartedAt:'2026-01-01T00:00:00Z'},Config:{Labels:{'com.docker.compose.project':name}},Mounts:[],NetworkSettings:{}}));
 const volumes:HostReceiptVolume[]=[];
 const executor=new QaExecutor({root,probes:{
  snapshot:()=>({host_free_bytes:100*1024**3,docker_free_bytes:100*1024**3,projects:barrierFixture?names.map((name,i)=>({name,containers:[containers[i].Id]})):[]}),
  inventory:()=>({fixture:true}),cleanupGuards:()=>{},containers:()=>containers,hostReceiptVolumes:()=>volumes,activeJobs:()=>[],
 }});
 try{
  const scope=barrierFixture?{kind:'tests',purpose:'Synthetic barrier process crash',requiresDocker:true,acceptanceScope:'job-barrier-fixture' as const,retainExistingProjects:names,monitoredTestQaProjects:hostReceiptProjectIdentities(containers,volumes)}:{kind:mode==='backup'?'recovery':'unit-process',purpose:'Isolated real-process lifecycle fixture',requiresDocker:false};
  await executor.run(scope,async qa=>{
   qa.reserve({required_free_bytes:1024**2,reserve_bytes:256*1024});
   const path=join(executor.root,'var',...(mode==='backup'?['backups']:[]),'fixture-'+process.pid+'.txt');
   qa.registerResource({kind:mode==='backup'?'backup':'file',id:path,path,owned:true,disposition:'retain'});
   mkdirSync(join(root,'var',...(mode==='backup'?['backups']:[])),{recursive:true});writeFileSync(path,'retained process fixture\n');qa.markResource(path,'created');
   if(mode==='hold-barrier'||mode==='hold-planned-barrier'){
    const id='synthetic-durable-quiescence';qa.registerResource({kind:'qa-runtime-quiescence',id,owned:true,disposition:'retain'});
    if(mode==='hold-barrier')qa.markResource(id,'created',{barrier_identity:'fixture-barrier'});
   }
   if(barrierFixture){
    qa.registerResource({kind:'container',id:'ca-tests-123456abcdef',owned:true,disposition:'disposable'});
    if(mode==='hold-fixture-container')qa.markResource('ca-tests-123456abcdef','created',{container_id:'a'.repeat(64)});
   }
   console.log(JSON.stringify({event:'acquired',pid:process.pid,path}));
   if(mode==='hold-child'){
    const ownedChild=spawn(process.execPath,['-e','setInterval(()=>{},1000)'],{stdio:'ignore'});
    qa.trackChild(ownedChild);console.log(JSON.stringify({event:'tracked-child',pid:ownedChild.pid}));
   }
   if(mode==='hold'||mode==='hold-child'||mode==='hold-barrier'||mode==='hold-planned-barrier'||barrierFixture)await new Promise<void>(resolve=>{
    const keepAlive=setInterval(()=>{},1000);
    process.once('SIGUSR2',()=>{clearInterval(keepAlive);resolve();});
   });
   if(mode==='exit-code')process.exitCode=9;
  });
 }catch(error){console.error(error instanceof Error?error.message:String(error));process.exitCode=2;}
}
