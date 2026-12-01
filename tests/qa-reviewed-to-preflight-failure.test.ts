import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,realpathSync,readFileSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {QaExecutor,processIdentity,type QaResource} from '../scripts/qa-executor';
import {createReceiptWorkspace} from '../scripts/qa-source-receipt';

test('failed runtime preflight before journal remains reconcilable and retained',async()=>{
 const root=realpathSync(mkdtempSync(join(tmpdir(),'reviewed-to-preflight-fixture-')));
 let ownerAlive=true,runId='';
 const noUse=(rows:QaResource[])=>rows.filter(r=>r.path||r.kind==='volume').map(r=>({
  resource_id:r.id,path:r.path,open_paths:[],filesystem_mounts:[],bind_mounts:[],volume_references:[],
 }));
 const qa=new QaExecutor({root,probes:{
  inventory:()=>({fixture:true}),snapshot:()=>({host_free_bytes:100*1024**3,projects:[]}),
  processIdentity:pid=>{
   const actual=processIdentity(pid);
   return !ownerAlive&&pid===process.pid&&actual?{...actual,start:'synthetic reviewer'}:actual;
  },resourceUsage:noUse,
 }});
 try{
  await assert.rejects(()=>qa.run({kind:'reviewed-to',purpose:'synthetic runtime preflight failure',requiresDocker:false},async run=>{
   runId=run.record.id;run.reserve({required_free_bytes:2*1024**3,reserve_bytes:1024**3});
   createReceiptWorkspace(run);
   run.commandSync('python3',['-B','-c','raise SystemExit(7)'],{timeout:30000});
   throw new Error('Unreachable: the helper must fail before journal registration');
  }),/command failed\/contained/);
  const ledgerPath=join(root,'var/jobs',runId,'retention.json');
  const before=JSON.parse(readFileSync(ledgerPath,'utf8'));
  assert.equal(before.status,'failed');
  assert.equal(before.resources.some((r:{kind:string})=>r.kind==='receipt-journal'),false);
  ownerAlive=false;
  qa.reconcile({runId,decision:'retain',reason:'Synthetic runtime helper failed before a receipt journal was registered'});
  const after=JSON.parse(readFileSync(ledgerPath,'utf8'));
  assert.equal(after.status,'retained');
  assert.ok(after.resources.some((r:{kind:string;disposition:string})=>r.kind==='receipt-workspace'&&r.disposition==='retain'));
 }finally{
  writeFileSync(join(root,'fixture-retention.json'),JSON.stringify({owner:'qa-reviewed-to-preflight-failure.test.ts',
   purpose:'Synthetic failed preflight and reconciliation',decision:'retain',review:'Review before cleanup',runId}));
  console.error(`Fixture de preflight mantida: ${root}`);
 }
});
