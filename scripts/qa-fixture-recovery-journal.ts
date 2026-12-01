/** Local append-only journal primitives for a supervised fixture recovery.
 * The hash chain detects partial/corrupt local history; it is not an external
 * signature and cannot resist an operator who rewrites the whole workspace. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {constants,closeSync,existsSync,fsyncSync,fstatSync,lstatSync,openSync,readFileSync,realpathSync,unlinkSync,writeSync} from 'node:fs';
import {join} from 'node:path';

export type FixtureRecoveryState='admitted'|'container_identity_verified_stopped'|'start_intent'|'start_acknowledged'|'database_identity_verified'|'classified_absent'|'present_exact'|'uncertain'|'release_intent'|'release_acknowledged'|'postcondition_verified_absent'|'retained_interrupted'|'review_required'|'retained_final';
export interface RecoveryProcessIdentity {pid:number;start:string;host:string;}
export interface RecoveryJournalEvent {
 schema:'curriculos/qa-fixture-recovery-event-v1';sequence:number;from:FixtureRecoveryState|null;to:FixtureRecoveryState;
 target_run_id:string;target_ledger_sha256:string;process:RecoveryProcessIdentity;at:string;
 result:Record<string,string|number|boolean|null>;previous_sha256:string|null;event_sha256:string;
}

const fileName='recovery-events.jsonl';
const lockName='recovery-events.writer.lock';
const digestPattern=/^[a-f0-9]{64}$/;
const targetPattern=/^qa-tests-[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
export interface RecoveryDirectoryIdentity {dev:bigint;ino:bigint;}
const transitions:Record<string,FixtureRecoveryState[]>={
 '': ['admitted'],
 admitted:['container_identity_verified_stopped','retained_interrupted','review_required'],
 container_identity_verified_stopped:['start_intent','retained_interrupted','review_required'],
 start_intent:['start_acknowledged','retained_interrupted','review_required'],
 start_acknowledged:['database_identity_verified','retained_interrupted','review_required'],
 database_identity_verified:['classified_absent','present_exact','uncertain','retained_interrupted','review_required'],
 classified_absent:['retained_final','review_required'],
 present_exact:['release_intent','retained_interrupted','review_required'],
 release_intent:['release_acknowledged','retained_interrupted','review_required'],
 release_acknowledged:['postcondition_verified_absent','retained_interrupted','review_required'],
 postcondition_verified_absent:['retained_final','review_required'],
 uncertain:['retained_interrupted','review_required'],
 retained_interrupted:['review_required','retained_final'],
 review_required:['retained_final'],
 retained_final:[],
};

function canonical(value:unknown):string{
 if(value===null||typeof value!=='object')return JSON.stringify(value);
 if(Array.isArray(value))return `[${value.map(canonical).join(',')}]`;
 const row=value as Record<string,unknown>;
 return `{${Object.keys(row).sort().map(key=>`${JSON.stringify(key)}:${canonical(row[key])}`).join(',')}}`;
}
function hashEvent(value:Omit<RecoveryJournalEvent,'event_sha256'>){return createHash('sha256').update(canonical(value)).digest('hex');}

const resultFields:Record<FixtureRecoveryState,string[]>= {
 admitted:['classification'],container_identity_verified_stopped:['running','identity_match'],start_intent:['requested'],
 start_acknowledged:['running','readback'],database_identity_verified:['identity_match'],classified_absent:['signals_absent'],
 present_exact:['objects_exact'],uncertain:['reason_code'],release_intent:['requested'],release_acknowledged:['commit_acknowledged'],
 postcondition_verified_absent:['signals_absent','independent_readback'],retained_interrupted:['reason_code'],
 review_required:['reason_code'],retained_final:['decision'],
};
const reasonCodes=new Set(['crash','ack_unknown','readback_unavailable','inventory_uncertain','identity_mismatch','operator_review','write_failure','interrupted']);
function assertSafeResult(state:FixtureRecoveryState,result:Record<string,string|number|boolean|null>){
 assert.ok(result&&typeof result==='object'&&!Array.isArray(result),'Journal result must be an object');
 const keys=Object.keys(result).sort(),required=[...resultFields[state]].sort();
 assert.deepEqual(keys,required,`Journal result fields must be complete and exact for ${state}`);
 for(const value of Object.values(result))assert.ok(typeof value==='boolean'||typeof value==='string','Journal result values must be boolean or string');
 switch(state){
  case 'admitted':assert.equal(result.classification,'pending');break;
  case 'container_identity_verified_stopped':assert.equal(result.running,false);assert.equal(result.identity_match,true);break;
  case 'start_intent':assert.equal(result.requested,true);break;
  case 'start_acknowledged':assert.equal(result.running,true);assert.equal(result.readback,true);break;
  case 'database_identity_verified':assert.equal(result.identity_match,true);break;
  case 'classified_absent':assert.equal(result.signals_absent,true);break;
  case 'present_exact':assert.equal(result.objects_exact,true);break;
  case 'uncertain':case 'retained_interrupted':case 'review_required':
   assert.ok(typeof result.reason_code==='string'&&reasonCodes.has(result.reason_code),'Journal reason code is not allowlisted');break;
  case 'release_intent':assert.equal(result.requested,true);break;
  case 'release_acknowledged':assert.equal(result.commit_acknowledged,true);break;
  case 'postcondition_verified_absent':assert.equal(result.signals_absent,true);assert.equal(result.independent_readback,true);break;
  case 'retained_final':assert.equal(result.decision,'retain');break;
 }
}

/** Validate the exact evidence required for one state. Used by both writer
 * and reader so a syntactically valid chain cannot claim a positive state
 * with missing, false, or cross-state evidence. */
export function validateFixtureRecoveryResult(state:FixtureRecoveryState,result:unknown){
 assertSafeResult(state,result as Record<string,string|number|boolean|null>);
 return result;
}

function validateEvent(event:unknown,index:number,previous:RecoveryJournalEvent|null,targetRunId:string,targetLedgerSha256:string){
 assert.ok(event&&typeof event==='object'&&!Array.isArray(event),'Invalid recovery journal event');
 const row=event as RecoveryJournalEvent;
 assert.deepEqual(Object.keys(row).sort(),['at','event_sha256','from','previous_sha256','process','result','schema','sequence','target_ledger_sha256','target_run_id','to'].sort(),'Unexpected recovery journal event field');
 assert.equal(row.schema,'curriculos/qa-fixture-recovery-event-v1');
 assert.equal(row.sequence,index+1,'Recovery journal sequence gap or duplicate');
 assert.equal(row.from,previous?.to??null,'Recovery journal predecessor state mismatch');
 assert.ok(transitions[row.from??'']?.includes(row.to),'Illegal recovery state transition');
 assert.equal(row.target_run_id,targetRunId,'Recovery journal target changed');
 assert.equal(row.target_ledger_sha256,targetLedgerSha256,'Recovery journal ledger pin changed');
 assert.ok(row.process&&typeof row.process==='object'&&!Array.isArray(row.process),'Invalid process identity');
 assert.deepEqual(Object.keys(row.process).sort(),['host','pid','start'],'Unexpected process identity field');
 assert.ok(Number.isSafeInteger(row.process.pid)&&row.process.pid>0&&typeof row.process.start==='string'&&row.process.start.length>0&&typeof row.process.host==='string'&&row.process.host.length>0,'Invalid process identity');
 assert.ok(Number.isFinite(Date.parse(row.at)),'Invalid recovery journal timestamp');
 validateFixtureRecoveryResult(row.to,row.result);
 assert.equal(row.previous_sha256,previous?.event_sha256??null,'Recovery journal hash chain is broken');
 const {event_sha256,...unsigned}=row;
 assert.match(event_sha256,digestPattern,'Invalid recovery journal event hash');
 assert.equal(hashEvent(unsigned),event_sha256,'Recovery journal event hash mismatch');
 return row;
}

/** Validate newline-delimited canonical events against one pinned target. */
export function validateFixtureRecoveryJournal(bytes:Buffer,targetRunId:string,targetLedgerSha256:string):RecoveryJournalEvent[]{
 assert.match(targetRunId,targetPattern,'Invalid recovery journal target id');assert.match(targetLedgerSha256,digestPattern,'Invalid recovery journal ledger hash');
 assert.ok(bytes.length<=8*1024*1024,'Recovery journal exceeds its bounded size');
 if(bytes.length===0)return [];
 assert.equal(bytes[bytes.length-1],0x0a,'Recovery journal has a truncated final event');
 const lines=bytes.toString('utf8').slice(0,-1).split('\n');assert.ok(lines.length<=4096,'Recovery journal exceeds event limit');
 const events:RecoveryJournalEvent[]=[];let previous:RecoveryJournalEvent|null=null;
 for(let index=0;index<lines.length;index++){
  assert.ok(lines[index].length>0,'Recovery journal contains an empty event');
  const parsed=JSON.parse(lines[index]);assert.equal(canonical(parsed),lines[index],'Recovery journal event is not canonical JSON');
  previous=validateEvent(parsed,index,previous,targetRunId,targetLedgerSha256);events.push(previous);
 }
 return events;
}

/** Recheck that an already-opened run directory still names the same object.
 * Node's portable fs API lacks openat(2); callers must treat a detected change
 * as a hard stop. This narrows observable path swaps, not hostile same-UID
 * races in the tiny interval between check and path-based syscall. */
export function assertRecoveryJournalDirectoryIdentity(directory:string,expected:RecoveryDirectoryIdentity){
 assert.equal(realpathSync(directory),directory,'Recovery journal directory is no longer canonical');
 const current=lstatSync(directory,{bigint:true});
 assert.ok(current.isDirectory()&&!current.isSymbolicLink()&&current.dev===expected.dev&&current.ino===expected.ino,'Recovery journal directory identity changed');
}

function syncDirectory(directory:string){const fd=openSync(directory,constants.O_RDONLY|constants.O_NOFOLLOW);try{fsyncSync(fd);}finally{closeSync(fd);}}
function writeAll(fd:number,bytes:Buffer){let offset=0;while(offset<bytes.length)offset+=writeSync(fd,bytes,offset,bytes.length-offset);}

/** Persist one validated transition in a private run directory. This function
 * has no Docker, SQL, executor, or recovery authority. */
export function appendFixtureRecoveryEvent(directory:string,input:{from:FixtureRecoveryState|null;to:FixtureRecoveryState;target_run_id:string;target_ledger_sha256:string;process:RecoveryProcessIdentity;at?:string;result:Record<string,string|number|boolean|null>}):RecoveryJournalEvent{
 assert.equal(realpathSync(directory),directory,'Recovery journal directory must be canonical');
 const dirBefore=lstatSync(directory,{bigint:true});assert.ok(dirBefore.isDirectory()&&!dirBefore.isSymbolicLink()&&(dirBefore.mode&0o777n)===0o700n,'Recovery journal directory must be private');
 if(process.getuid!==undefined)assert.equal(dirBefore.uid,BigInt(process.getuid()),'Recovery journal directory owner differs');
 const directoryIdentity={dev:dirBefore.dev,ino:dirBefore.ino};
 assert.match(input.target_run_id,targetPattern);assert.match(input.target_ledger_sha256,digestPattern);
 assert.ok(transitions[input.from??'']?.includes(input.to),'Illegal recovery state transition');validateFixtureRecoveryResult(input.to,input.result);
 assert.ok(Number.isSafeInteger(input.process.pid)&&input.process.pid>0&&typeof input.process.start==='string'&&input.process.start.length>0&&typeof input.process.host==='string'&&input.process.host.length>0,'Invalid process identity');
 assert.ok(Number.isFinite(Date.parse(input.at??new Date().toISOString())),'Invalid recovery journal timestamp');
 assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);
 const lockPath=join(directory,lockName);const lockFd=openSync(lockPath,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);
 const lockStat=fstatSync(lockFd,{bigint:true});let writeStarted=false,completed=false,lockClosed=false;
 try{
  const lockRecord=Buffer.from(canonical({schema:'curriculos/qa-fixture-recovery-writer-lock-v1',pid:process.pid,host:input.process.host,target_run_id:input.target_run_id,opened_at:new Date().toISOString()})+'\n');
  assert.ok(lockStat.isFile()&&(lockStat.mode&0o777n)===0o600n,'Recovery journal writer lock mode changed');
  writeAll(lockFd,lockRecord);fsyncSync(lockFd);closeSync(lockFd);lockClosed=true;assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);syncDirectory(directory);
  const path=join(directory,fileName),exists=existsSync(path);let prior:RecoveryJournalEvent[]=[],priorStat:ReturnType<typeof lstatSync> | undefined;
  if(exists){
   assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);
   const stat=lstatSync(path,{bigint:true});assert.ok(stat.isFile()&&!stat.isSymbolicLink()&&(stat.mode&0o777n)===0o600n&&stat.size<=8n*1024n*1024n,'Recovery journal path is not a bounded private regular file');priorStat=stat;
   prior=validateFixtureRecoveryJournal(readFileSync(path),input.target_run_id,input.target_ledger_sha256);
   const afterRead=lstatSync(path,{bigint:true});assert.ok(stat.dev===afterRead.dev&&stat.ino===afterRead.ino&&stat.size===afterRead.size,'Recovery journal changed during validation');
  }else assert.equal(input.from,null,'First recovery journal event must have no predecessor');
  assert.ok(prior.length<4096,'Recovery journal event limit reached');
  const previous=prior.at(-1)??null;assert.equal(input.from,previous?.to??null,'Recovery event predecessor state changed');
  const unsigned={schema:'curriculos/qa-fixture-recovery-event-v1' as const,sequence:prior.length+1,from:input.from,to:input.to,target_run_id:input.target_run_id,target_ledger_sha256:input.target_ledger_sha256,process:input.process,at:input.at??new Date().toISOString(),result:input.result,previous_sha256:previous?.event_sha256??null};
  const event:RecoveryJournalEvent={...unsigned,event_sha256:hashEvent(unsigned)};validateEvent(event,prior.length,previous,input.target_run_id,input.target_ledger_sha256);
  const line=canonical(event)+'\n',bytes=Buffer.from(line),existingBytes=BigInt(priorStat?.size??0);
  assert.ok(existingBytes+BigInt(bytes.length)<=8n*1024n*1024n,'Recovery journal byte limit would be exceeded');
  assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);
  const flags=constants.O_WRONLY|constants.O_APPEND|constants.O_NOFOLLOW|(exists?0:constants.O_CREAT|constants.O_EXCL);
  const fd=openSync(path,flags,0o600);
  try{
   const opened=fstatSync(fd,{bigint:true});assert.ok(opened.isFile()&&(opened.mode&0o777n)===0o600n,'Recovery journal file mode changed');
   if(exists){assert.ok(priorStat&&opened.dev===priorStat.dev&&opened.ino===priorStat.ino,'Recovery journal identity changed before append');assert.equal(opened.size,priorStat.size,'Recovery journal changed before append');}
   assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);writeStarted=true;writeAll(fd,bytes);fsyncSync(fd);
  }finally{closeSync(fd);}
  assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);syncDirectory(directory);completed=true;return event;
 }finally{
  if(!lockClosed)closeSync(lockFd);
  if(!writeStarted||completed){
   assertRecoveryJournalDirectoryIdentity(directory,directoryIdentity);
   const current=lstatSync(lockPath,{bigint:true});assert.ok(current.isFile()&&!current.isSymbolicLink()&&current.dev===lockStat.dev&&current.ino===lockStat.ino,'Recovery journal writer lock identity changed');
   unlinkSync(lockPath);syncDirectory(directory);
  }
 }
}
