/** Admission for a reviewed TO-EI receipt. No executable real-data CLI. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync,readdirSync,realpathSync} from 'node:fs';
import {join,relative,resolve,sep} from 'node:path';
import type {QaRun} from './qa-executor';

const GIB=1024**3;
const PINNED:Record<string,[string,string]>={
 base:['data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'],
 delta:['var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json','97db4be22c1a8d61c966df11a2dea4b0a19e3a3a9a22bf0dee7b804776e3b512'],
 evidence:['docs/evidence/source-audit-to/progressive-core-20261105/soft-hyphen-delta-candidate.json','0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732'],
 drafts:['var/jobs/to-ei-position-binding-20261105/unbound-sample-drafts-with-position.json','e640390190b627ba9bd48396680774062d6739db7f8b669d4f415f0901cdae18'],
};
const digest=(bytes:Buffer|string)=>createHash('sha256').update(bytes).digest('hex');

/** Bind the immutable TO request before the watchdog or receipt is created.
 * Call only after reserving a measured budget and creating the owned child.
 */
export function planReviewedTo(qa:QaRun,createdAt:string,reviewedPipelineSha256:string){
 const budget=qa.record.budget;
 assert.ok(budget && (budget.reserve_bytes??0)>=20*GIB && budget.required_free_bytes-(budget.reserve_bytes??0)>=4*GIB,
  'Reviewed TO requires at least 20 GiB reserve and 4 GiB growth budget; calculate a larger budget when needed');
 assert.ok(Number.isFinite(Date.parse(createdAt))&&new Date(createdAt).toISOString()===createdAt,'createdAt must be a UTC ISO instant');
 const child=join(qa.directory,'receipt-workspace');
 const matches=qa.record.resources.filter(r=>r.kind==='receipt-workspace'&&r.path===child);
 assert.equal(matches.length,1,'One registered child workspace is required');
 const row=matches[0],info=lstatSync(child,{bigint:true});
 assert.ok(row.owned&&row.disposition==='retain'&&row.status==='created'&&info.isDirectory()&&!info.isSymbolicLink()&&
  (info.mode&0o777n)===0o700n&&(process.getuid===undefined||info.uid===BigInt(process.getuid()))&&
  String(info.dev)===row.metadata?.device&&String(info.ino)===row.metadata?.inode,'Child workspace identity mismatch');
 const inputs:Record<string,string|boolean>={reviewed_to_request:'to-ei-reviewed-v1',reviewed_to_created_at:createdAt,receipt_child_workspace:true};
 for(const [key,[name,expected]] of Object.entries(PINNED)){
  const path=resolve(child,name),rel=relative(child,path);
  assert.ok(rel&&!rel.startsWith('..'+sep)&&rel!=='..'&&realpathSync(path)===path&&lstatSync(path).isFile(),'Unsafe reviewed input');
  assert.equal(digest(readFileSync(path)),expected,`Reviewed TO ${key} identity mismatch`);
  inputs[`reviewed_to_${key}_path`]=name;inputs[`reviewed_to_${key}_sha256`]=expected;
 }
 // Preserve every explicit documentary proof referenced by the reviewed
 // drafts, plus the source PDF. The inventory is bound before the watchdog.
 const drafts=JSON.parse(readFileSync(join(child,PINNED.drafts[0]),'utf8')) as {samples?:unknown[]};
 const base=JSON.parse(readFileSync(join(child,PINNED.base[0]),'utf8')) as {sources?:Array<{id?:string;local_path?:string;sha256?:string}>};
 assert.ok(Array.isArray(drafts.samples));
 const source=(base.sources??[]).filter(s=>s.id==='to-dct-ei');assert.equal(source.length,1);
 const pins=new Map<string,string>();
 function add(path:unknown,sha:unknown){
  assert.ok(typeof path==='string'&&path.length>0&&typeof sha==='string'&&/^[a-f0-9]{64}$/.test(sha),'Invalid documentary pin');
  assert.ok(!pins.has(path)||pins.get(path)===sha,'Conflicting documentary pin');pins.set(path,sha);
 }
 function collect(value:unknown):void{
  if(Array.isArray(value)){value.forEach(collect);return;}
  if(!value||typeof value!=='object')return;
  const record=value as Record<string,unknown>;
  if('path' in record||'sha256' in record){assert.deepEqual(Object.keys(record).sort(),['path','sha256']);add(record.path,record.sha256);return;}
  Object.values(record).forEach(collect);
 }
 add(source[0].local_path,source[0].sha256);
 for(const sample of drafts.samples){
  assert.ok(sample&&typeof sample==='object');const row=sample as Record<string,unknown>;
  assert.ok(row.position_attestation&&typeof row.position_attestation==='object');
  collect(row.position_attestation);if(row.typographic_equivalence)collect(row.typographic_equivalence);
 }
 const ordered=[...pins].sort(([a],[b])=>a<b?-1:a>b?1:0);
 for(const [name,expected] of ordered){
  const path=resolve(child,name),rel=relative(child,path);
  assert.ok(rel&&!rel.startsWith('..'+sep)&&rel!=='..'&&realpathSync(path)===path&&lstatSync(path).isFile(),'Unsafe documentary input');
  assert.equal(digest(readFileSync(path)),expected,'Documentary input changed');
 }
 const proofPins=JSON.stringify(ordered);
 // QaRun's scalar ledger values are capped at 2,000 characters.
 assert.ok(proofPins.length<=2000,'Documentary inventory exceeds ledger field limit');
 inputs.reviewed_to_proof_pins=proofPins;
 const pipeline=join(child,'pipeline');assert.equal(realpathSync(pipeline),pipeline,'Child pipeline must be canonical');
 const files=readdirSync(pipeline).filter(name=>name.endsWith('.py')).sort();assert.ok(files.length,'Child pipeline is empty');
 const all=files.map(name=>{const path=join(pipeline,name),stat=lstatSync(path);assert.ok(stat.isFile()&&!stat.isSymbolicLink());return `${name}:${digest(readFileSync(path))}\n`;}).join('');
 assert.match(reviewedPipelineSha256,/^[a-f0-9]{64}$/,'A previously reviewed pipeline hash is required');
 assert.equal(digest(all),reviewedPipelineSha256,'Child pipeline differs from the reviewed identity');
 inputs.reviewed_to_pipeline_sha256=reviewedPipelineSha256;
 qa.setInputs(inputs);
 qa.registerResource({kind:'receipt-journal',id:'receipt-journal',path:join(qa.directory,'receipt-intent.json'),owned:true,disposition:'retain'});
}
