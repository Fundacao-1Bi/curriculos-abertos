import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {planSamplePreservation,verifySamplePreservationReceipt,type SamplePreservationInput} from '../src/domain/sample-preservation';
const hash=(v:string|Buffer)=>createHash('sha256').update(v).digest('hex');
const clone=<T>(v:T):T=>structuredClone(v);
function setup(){
 const source={id:'source',uf:'SP',sha256:'a'.repeat(64)};
 const item={id:'item',source_id:'source',uf:'SP',code:'EF01',text:'Texto verdadeiro',kind:'habilidade',positions:[{stage:'EF',component:'Ciências'}],evidence:[{source_id:'source',page:5,excerpt:'Texto verdadeiro'}]};
 const sample={item_id:'item',source_id:'source',uf:'SP',stage:'EF',component:'Ciências',code:'EF01',page:5,artifact_sha256:source.sha256,literal_text_in_page:true};
 const input:SamplePreservationInput={base:{publication:'base',artifact_sha256:'b'.repeat(64)},raw:{publication:'raw',artifact_sha256:'c'.repeat(64)},target_source_ids:['source'],base_sources:new Map([['source',clone(source)]]),candidate_sources:new Map([['source',clone(source)]]),base_items:new Map([['item',clone(item)]]),candidate_items:new Map([['item',clone(item)]]),base_samples:[sample],raw_samples:[]};
 return{input,item,sample,source};
}
function sidecar(input:SamplePreservationInput,item:Record<string,unknown>,subject:'base'|'raw'='base'){
 const source=input.candidate_sources.get('source')!;
 const sample={item_id:item.id,source_id:'source',uf:'SP',stage:'EF',component:'Ciências',code:item.code,page:5,artifact_sha256:source.sha256,literal_text_in_page:true,text_sha256:hash(String(item.text)),position:item.positions,evidence:item.evidence};
 const reference=input[subject];const bytes=Buffer.from(JSON.stringify({kind:'progressive-sample-sidecar-not-publication',publication:reference.publication,manifest_sha256:reference.artifact_sha256,source_id:'source',artifact_sha256:source.sha256,samples:[sample]}));
 return{bytes,sha256:hash(bytes)};
}
test('preserves unchanged target samples and records changed anchors as dropped',()=>{
 const {input}=setup();assert.equal(planSamplePreservation(input).samples.length,1);
 for(const [field,value] of [['text','alterado'],['code','EF02'],['positions',[]],['evidence',[]],['source_id','other'],['uf','RJ']] as const){
  const copy=setup().input;copy.candidate_items.get('item')![field]=value;
  const result=planSamplePreservation(copy);assert.equal(result.samples.length,0,field);assert.equal(result.dropped.length,1,field);
 }
 input.candidate_sources.get('source')!.sha256='d'.repeat(64);assert.equal(planSamplePreservation(input).dropped.length,1);
});
test('does not inherit a legacy anchor without page, code or nonempty evidence',()=>{
 const {input}=setup();input.base_items.get('item')!.evidence=[{source_id:'source',page:5,excerpt:' '}];assert.equal(planSamplePreservation(input).samples.length,0);
});
test('sidecar must cite same immutable artifact and exact published target text, position and evidence',()=>{
 const {input,item}=setup();input.base_samples=[];input.sidecar=sidecar(input,item);
 assert.equal(planSamplePreservation(input).samples.length,1);
 input.candidate_items.get('item')!.text='Texto corrigido';assert.throws(()=>planSamplePreservation(input),/SAMPLE_SIDECAR_ITEM_MISMATCH/);
 input.sidecar=sidecar(input,input.candidate_items.get('item')!,'raw');assert.equal(planSamplePreservation(input).samples.length,1);
 input.candidate_items.get('item')!.positions=[];assert.throws(()=>planSamplePreservation(input),/SAMPLE_SIDECAR_ITEM_MISMATCH/);
});
test('sidecar digest, identity and collision are checked',()=>{
 const {input,item,sample}=setup();input.base_samples=[];input.sidecar=sidecar(input,item);const a=planSamplePreservation(input);
 input.sidecar.sha256='f'.repeat(64);assert.throws(()=>planSamplePreservation(input),/SAMPLE_SIDECAR_SHA_MISMATCH/);
 input.sidecar=sidecar(input,item);input.raw={...input.raw,artifact_sha256:'d'.repeat(64)};const b=planSamplePreservation(input);assert.notEqual(a.identity_sha256,b.identity_sha256);
 input.base_samples=[sample];assert.throws(()=>planSamplePreservation(input),/SAMPLE_CONFLICT/);
});
test('changed sample decision changes identity and unchanged raw duplicate deduplicates',()=>{
 const {input,sample}=setup();const a=planSamplePreservation(input);input.raw_samples=[clone(sample)];assert.equal(planSamplePreservation(input).samples.length,1);
 input.candidate_items.get('item')!.text='Mudança';input.raw_samples=[];assert.notEqual(planSamplePreservation(input).identity_sha256,a.identity_sha256);
});
test('sidecar cannot follow changed source, code, evidence or an unrelated manifest',()=>{
 for(const field of ['code','evidence','source'] as const){
  const {input,item}=setup();input.base_samples=[];input.sidecar=sidecar(input,item);
  if(field==='source')input.candidate_sources.get('source')!.sha256='d'.repeat(64);
  else if(field==='code')input.candidate_items.get('item')!.code='EF02';
  else input.candidate_items.get('item')!.evidence=[{source_id:'source',page:5,excerpt:'different'}];
  assert.throws(()=>planSamplePreservation(input),/SAMPLE_SIDECAR_ITEM_MISMATCH/,field);
 }
 const {input,item}=setup();input.base_samples=[];input.sidecar=sidecar(input,item);
 input.base={...input.base,artifact_sha256:'d'.repeat(64)};
 assert.throws(()=>planSamplePreservation(input),/SAMPLE_SIDECAR_PIN_MISMATCH/);
});
test('a claimed year stratum must occur in the sampled position',()=>{
 const {input,item}=setup();input.base_samples=[];Object.assign(item,{positions:[{stage:'EF',component:'Ciências',years:[1,2]}]});
 input.base_items.get('item')!.positions=clone(item.positions);input.candidate_items.get('item')!.positions=clone(item.positions);
 const original=JSON.parse(sidecar(input,item).bytes.toString());original.samples[0].year_stratum=2;
 let bytes=Buffer.from(JSON.stringify(original));input.sidecar={bytes,sha256:hash(bytes)};assert.equal(planSamplePreservation(input).samples.length,1);
 original.samples[0].year_stratum=9;bytes=Buffer.from(JSON.stringify(original));input.sidecar={bytes,sha256:hash(bytes)};
 assert.throws(()=>planSamplePreservation(input),/SAMPLE_SIDECAR_ITEM_MISMATCH/);
});
test('persisted plan is bound to samples, dropped decisions, source targets and immutable artifacts',()=>{
 const {input}=setup();const plan=planSamplePreservation(input),receipt={mode:'compatible-v1',...plan};
 const verify=(r:unknown,samples=plan.samples)=>verifySamplePreservationReceipt(r,{base:input.base,raw:input.raw,target_source_ids:input.target_source_ids,samples});
 assert.equal(verify(receipt),true);
 assert.equal(verify({...receipt,identity_sha256:'f'.repeat(64)}),false);
 assert.equal(verify({...receipt,dropped:[{key:'unexpected',reason:'target_item_or_anchor_changed'}]}),false);
 assert.equal(verify(receipt,[{...plan.samples[0],code:'forged'}]),false);
 assert.equal(verify({...receipt,identity:{...plan.identity,sidecar_sha256:'d'.repeat(64)}}),false);
 assert.equal(verifySamplePreservationReceipt(receipt,{base:{...input.base,artifact_sha256:'f'.repeat(64)},raw:input.raw,target_source_ids:input.target_source_ids,samples:plan.samples}),false);
});
