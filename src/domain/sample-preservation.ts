/** Pure planner for preserving bound samples across a source replacement.
 * No database, publication, or file is modified by this module.
 */
import {createHash} from 'node:crypto';

type Row=Record<string,unknown>;
type JsonMap=ReadonlyMap<string,Row>;
export interface SamplePreservationInput {
 base:{publication:string;artifact_sha256:string};
 raw:{publication:string;artifact_sha256:string};
 target_source_ids:readonly string[];
 base_sources:JsonMap;
 candidate_sources:JsonMap;
 base_items:JsonMap;
 candidate_items:JsonMap;
 base_samples:readonly Row[];
 raw_samples:readonly Row[];
 sidecar?:{bytes:Buffer;sha256:string};
}
const sha=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
const isSha=(value:unknown):value is string=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
const object=(value:unknown):value is Row=>!!value&&typeof value==='object'&&!Array.isArray(value);
function canonical(value:unknown):string {
 if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
 if(object(value))return '{'+Object.keys(value).sort().map(key=>JSON.stringify(key)+':'+canonical(value[key])).join(',')+'}';
 const encoded=JSON.stringify(value);if(encoded===undefined)throw new Error('SAMPLE_NON_JSON_VALUE');return encoded;
}
const same=(a:unknown,b:unknown)=>canonical(a)===canonical(b);
const key=(s:Row)=>canonical([s.uf,s.stage,s.component,s.item_id]);
function fail(code:string):never {throw new Error(code);}
function sampleShape(s:Row):boolean {
 return typeof s.item_id==='string'&&!!s.item_id&&typeof s.source_id==='string'&&!!s.source_id
  &&typeof s.uf==='string'&&typeof s.stage==='string'&&(typeof s.component==='string'||s.component===null)
  &&Object.hasOwn(s,'code')&&(typeof s.code==='string'||s.code===null)
  &&Number.isInteger(s.page)&&Number(s.page)>0&&isSha(s.artifact_sha256)
  &&typeof s.literal_text_in_page==='boolean';
}
function compatible(sample:Row,item:Row|undefined,source:Row|undefined,requireTextHash:boolean):boolean {
 if(!item||!source||!sampleShape(sample)||source.id!==sample.source_id||source.uf!==sample.uf
  ||source.sha256!==sample.artifact_sha256||item.id!==sample.item_id||item.source_id!==sample.source_id
  ||item.uf!==sample.uf||item.code!==sample.code||typeof item.text!=='string'||!item.text
  ||!Array.isArray(item.positions)||!Array.isArray(item.evidence))return false;
 if(requireTextHash&&!isSha(sample.text_sha256))return false;
 if(sample.text_sha256!==undefined&&(!isSha(sample.text_sha256)||sha(item.text)!==sample.text_sha256))return false;
 const scopePositions=item.positions.filter(p=>object(p)&&p.stage===sample.stage&&(p.component||p.area||null)===sample.component);
 if(!scopePositions.length)return false;
 if(sample.year_stratum!==undefined&&(!Number.isInteger(sample.year_stratum)||Number(sample.year_stratum)<1
  ||Number(sample.year_stratum)>12||!scopePositions.some(p=>object(p)&&Array.isArray(p.years)&&p.years.includes(sample.year_stratum))))return false;
 if(!item.evidence.some(e=>object(e)&&e.source_id===sample.source_id&&e.page===sample.page
  &&typeof e.excerpt==='string'&&!!e.excerpt.trim()))return false;
 if(sample.position!==undefined&&(!Array.isArray(sample.position)||!sample.position.length
  ||!sample.position.every(p=>scopePositions.some(existing=>same(existing,p)))
  ||(sample.year_stratum!==undefined&&!sample.position.some(p=>object(p)&&Array.isArray(p.years)&&p.years.includes(sample.year_stratum)))))return false;
 if(sample.evidence!==undefined&&!same(sample.evidence,item.evidence))return false;
 return true;
}
const comparedFields=['id','source_id','uf','code','text','positions','evidence','kind','publication_status','technical_validation_status'] as const;
function unchanged(base:Row,candidate:Row):boolean {
 return comparedFields.every(field=>same(base[field]??null,candidate[field]??null));
}
/** Preserve valid target samples and pin all decisions; new sidecars must be bound to base or RAW. */
export function planSamplePreservation(input:SamplePreservationInput) {
 if(!input.base.publication||!input.raw.publication||!isSha(input.base.artifact_sha256)||!isSha(input.raw.artifact_sha256))fail('SAMPLE_INPUT_PIN_INVALID');
 const targets=[...input.target_source_ids].sort();
 if(!targets.length||targets.some(x=>typeof x!=='string'||!x)||new Set(targets).size!==targets.length)fail('SAMPLE_TARGET_INVALID');
 const targetSet=new Set(targets),byKey=new Map<string,Row>(),dropped:{key:string;reason:string}[]=[];
 const add=(sample:Row)=>{const k=key(sample),old=byKey.get(k);if(old&&!same(old,sample))fail('SAMPLE_CONFLICT');if(!old)byKey.set(k,sample);};
 const seenBase=new Set<string>();
 for(const sample of input.base_samples){
  if(!object(sample)||!sampleShape(sample))fail('SAMPLE_BASE_INVALID');
  const k=key(sample);if(seenBase.has(k))fail('SAMPLE_BASE_DUPLICATE');seenBase.add(k);
  if(!targetSet.has(sample.source_id as string))continue;
  const baseItem=input.base_items.get(sample.item_id as string),next=input.candidate_items.get(sample.item_id as string);
  const bs=input.base_sources.get(sample.source_id as string),cs=input.candidate_sources.get(sample.source_id as string);
  if(!compatible(sample,baseItem,bs,false)||!compatible(sample,next,cs,false)||!baseItem||!next||!unchanged(baseItem,next)){
   dropped.push({key:k,reason:'target_item_or_anchor_changed'});continue;
  }
  add(sample);
 }
 for(const sample of input.raw_samples){
  if(!object(sample)||!sampleShape(sample)||!targetSet.has(sample.source_id as string)
   ||!compatible(sample,input.candidate_items.get(sample.item_id as string),input.candidate_sources.get(sample.source_id as string),false))fail('SAMPLE_RAW_INCOMPATIBLE');
  add(sample);
 }
 if(input.sidecar){
  if(!Buffer.isBuffer(input.sidecar.bytes)||input.sidecar.bytes.length>16*1024*1024)fail('SAMPLE_SIDECAR_SIZE_INVALID');
  if(!isSha(input.sidecar.sha256)||sha(input.sidecar.bytes)!==input.sidecar.sha256)fail('SAMPLE_SIDECAR_SHA_MISMATCH');
  let value:unknown;try{value=JSON.parse(input.sidecar.bytes.toString('utf8'));}catch{fail('SAMPLE_SIDECAR_INVALID');}
  if(!object(value)||value.kind!=='progressive-sample-sidecar-not-publication'||!Array.isArray(value.samples)||value.samples.length>10000||typeof value.source_id!=='string'||!targetSet.has(value.source_id)
   ||!isSha(value.artifact_sha256))fail('SAMPLE_SIDECAR_INVALID');
  const fromBase=value.publication===input.base.publication&&value.manifest_sha256===input.base.artifact_sha256;
  const fromRaw=value.publication===input.raw.publication&&value.manifest_sha256===input.raw.artifact_sha256;
  if(fromBase===fromRaw)fail('SAMPLE_SIDECAR_PIN_MISMATCH');
  for(const entry of value.samples){
   if(!object(entry)||entry.source_id!==value.source_id||entry.artifact_sha256!==value.artifact_sha256
    ||!Array.isArray(entry.position)||!entry.position.length||!Array.isArray(entry.evidence)||!entry.evidence.length
    ||!compatible(entry,input.candidate_items.get(entry.item_id as string),input.candidate_sources.get(entry.source_id as string),true)
    ||(fromBase&&(!compatible(entry,input.base_items.get(entry.item_id as string),input.base_sources.get(entry.source_id as string),true)
     ||!unchanged(input.base_items.get(entry.item_id as string)!,input.candidate_items.get(entry.item_id as string)!))))fail('SAMPLE_SIDECAR_ITEM_MISMATCH');
   add(entry);
  }
 }
 const samples=[...byKey.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([,sample])=>sample);
 dropped.sort((a,b)=>a.key.localeCompare(b.key));
 const identity={version:'sample-preservation-v1',base:input.base,raw:input.raw,target_source_ids:targets,
  sidecar_sha256:input.sidecar?.sha256??null,samples_sha256:sha(canonical(samples)),dropped_sha256:sha(canonical(dropped))};
 return {samples,dropped,identity,identity_sha256:sha(canonical(identity))};
}

/** Verify the persisted plan against the candidate's target samples and pins.
 * This checks identity and retention, not documentary correctness of a sample.
 */
export function verifySamplePreservationReceipt(value:unknown,input:{base:{publication:string;artifact_sha256:string};raw:{publication:string;artifact_sha256:string};target_source_ids:readonly string[];samples:readonly Row[]}):boolean {
 try{
  if(!object(value)||value.mode!=='compatible-v1'||!object(value.identity)||!Array.isArray(value.dropped)||!isSha(value.identity_sha256))return false;
  const identity=value.identity,targets=[...input.target_source_ids].sort();
  if(identity.version!=='sample-preservation-v1'||!same(identity.base,input.base)||!same(identity.raw,input.raw)
   ||!same(identity.target_source_ids,targets)||identity.sidecar_sha256!==null||!isSha(identity.samples_sha256)||!isSha(identity.dropped_sha256))return false;
  if(sha(canonical(identity))!==value.identity_sha256)return false;
  const sampleKeys=new Set<string>();for(const sample of input.samples){if(!object(sample)||!sampleShape(sample)||!targets.includes(sample.source_id as string))return false;const k=key(sample);if(sampleKeys.has(k))return false;sampleKeys.add(k);}
  const samples=[...input.samples].sort((a,b)=>key(a).localeCompare(key(b)));
  const dropped=value.dropped;if(dropped.some(entry=>!object(entry)||typeof entry.key!=='string'||entry.reason!=='target_item_or_anchor_changed'))return false;
  const sortedDropped=[...dropped].sort((a,b)=>String((a as Row).key).localeCompare(String((b as Row).key)));
  return sha(canonical(samples))===identity.samples_sha256&&sha(canonical(sortedDropped))===identity.dropped_sha256;
 }catch{return false;}
}
