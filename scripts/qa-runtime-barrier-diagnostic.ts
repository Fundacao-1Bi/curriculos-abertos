/** Deliberately excludes exception messages, paths, SQL, credentials and IDs. */
export type BarrierPhase='lease'|'watchdog'|'code-identity'|'resource-identity'|'container-identity'|'database-operation';
export function barrierFailure(phase:BarrierPhase,error:unknown){
 const category=error instanceof Error&&error.name==='AssertionError'?'guard-rejected':'operation-failed';
 return {schema:'curriculos/qa-barrier-failure-v1',phase,category,requires_review:true} as const;
}
/** Only a single exact, closed-shape child diagnostic may cross the boundary. */
export function safeBarrierStderr(stderr:string):string{
 try{
  const value=JSON.parse(stderr);
  const phases=['lease','watchdog','code-identity','resource-identity','container-identity','database-operation'];
  if(Object.keys(value).sort().join(',')==='category,phase,requires_review,schema'&&value.schema==='curriculos/qa-barrier-failure-v1'&&phases.includes(value.phase)&&['guard-rejected','operation-failed'].includes(value.category)&&value.requires_review===true)return JSON.stringify(value);
 }catch{/* Bootstrap or malformed diagnostics are never forwarded. */}
 return 'Barrier child failed; details withheld';
}
