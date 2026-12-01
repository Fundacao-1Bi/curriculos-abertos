import assert from 'node:assert/strict';
import test from 'node:test';
import {ExportRequestTimeout,exportRequestJson,pollExport} from '../src/shared/export-poll';

test('a stalled HTTP request is aborted and its timeout is reported',async()=>{
 let signal:AbortSignal|undefined;
 const fetcher=(_input:string|URL|Request,init?:RequestInit)=>{signal=init?.signal??undefined;return new Promise<Response>(()=>{});};
 await assert.rejects(exportRequestJson(fetcher as typeof fetch,'/api/v1/exportacoes',{},10),ExportRequestTimeout);
 assert.equal(signal?.aborted,true);
});

test('a stalled response body is also bounded',async()=>{
 const fetcher=async()=>({ok:true,json:()=>new Promise(()=>{})}) as Response;
 await assert.rejects(exportRequestJson(fetcher as typeof fetch,'/api/v1/exportacoes',{},10),ExportRequestTimeout);
});

test('polls one existing export until it is ready without creating another',async()=>{
 const calls:string[]=[];let waits=0;
 const fetcher=async(input:string|URL|Request)=>{calls.push(String(input));return Response.json(calls.length===1?{id:'job-1',status:'running'}:{id:'job-1',status:'succeeded',download_url:'/arquivo'});};
 const result=await pollExport('job-1',{fetcher:fetcher as typeof fetch,wait:async()=>{waits++;},attempts:3});
 assert.equal(result.download_url,'/arquivo');assert.deepEqual(calls,['/api/v1/exportacoes/job-1','/api/v1/exportacoes/job-1']);assert.equal(waits,1);
});

test('timeout keeps the caller able to consult the same job later',async()=>{
 let calls=0;const fetcher=async()=>{calls++;return Response.json({id:'job-2',status:'running'});};
 assert.equal(await pollExport('job-2',{fetcher:fetcher as typeof fetch,wait:async()=>{},attempts:2}),null);assert.equal(calls,2);
});

test('does not accept a different job or hide a status request failure',async()=>{
 await assert.rejects(pollExport('job-1',{fetcher:(async()=>Response.json({id:'job-2',status:'succeeded',download_url:'/arquivo'})) as typeof fetch,wait:async()=>{},attempts:1}),/não corresponde/);
 await assert.rejects(pollExport('job-1',{fetcher:(async()=>Response.json({error:{message:'Indisponível'}},{status:503})) as typeof fetch,wait:async()=>{},attempts:1}),/Indisponível/);
});

test('returns a failed job for the UI to report without creating a replacement',async()=>{
 const result=await pollExport('job-3',{fetcher:(async()=>Response.json({id:'job-3',status:'failed',error:'Falhou'})) as typeof fetch,wait:async()=>{throw Error('não deve esperar');},attempts:3});
 assert.equal(result.status,'failed');assert.equal(result.id,'job-3');
});

test('returns paused or succeeded-without-file without polling indefinitely',async()=>{
 for(const status of ['paused','succeeded']){
  let calls=0;const result=await pollExport('job-4',{fetcher:(async()=>{calls++;return Response.json({id:'job-4',status});}) as typeof fetch,wait:async()=>{throw Error('não deve esperar');},attempts:3});
  assert.equal(result.status,status);assert.equal(calls,1);
 }
});
