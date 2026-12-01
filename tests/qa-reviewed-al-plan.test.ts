import assert from 'node:assert/strict';
import {test} from 'node:test';
import {AL_BASE_SHA,AL_PDF,AL_PDF_SHA,validateAlControls} from '../scripts/qa-reviewed-al-plan';
import {planReviewedAl} from '../scripts/qa-reviewed-al';

function controls(){return {
 base:{id:'ca-update-eca79f490623fc39addc954989d5e83f',format:'curriculos-abertos/sharded-v1',schema_sha256:'a'.repeat(64),sources:[{id:'al-recal-ei-2019',uf:'AL',local_path:AL_PDF,sha256:AL_PDF_SHA}]},
 draft:{schema:'al-ei-p83-schema-context-delta-v1',status:'draft_not_ingestible',base_manifest_sha256:AL_BASE_SHA,schema_sha256:'a'.repeat(64),new_context_items:[{},{},{}],preserve_ids:[1,2,3,4,5]},
 };}
test('AL controls bind the draft, schema and source to the reviewed base',()=>{
 const {base,draft}=controls();validateAlControls(base,draft);
 assert.throws(()=>validateAlControls({...base,id:'different'},draft));
 assert.throws(()=>validateAlControls({...base,sources:[...base.sources,...base.sources]},draft));
 assert.throws(()=>validateAlControls({...base,sources:[{...base.sources[0],sha256:'b'.repeat(64)}]},draft));
 assert.throws(()=>validateAlControls(base,{...draft,schema_sha256:'b'.repeat(64)}));
 assert.throws(()=>validateAlControls(base,{...draft,status:'ready'}));
 assert.throws(()=>validateAlControls(base,{...draft,new_context_items:[{},{}]}));
});
test('AL binding refuses unadmitted or unreserved runs before reading a workspace',()=>{
 const qa:any={record:{kind:'tests',budget:{reserve_bytes:20*1024**3,required_free_bytes:24*1024**3}}};
 assert.throws(()=>planReviewedAl(qa,'2026-11-05T00:00:00.000Z','a'.repeat(64),'{}'));
 qa.record.kind='reviewed-al';qa.record.budget={reserve_bytes:1,required_free_bytes:2};
 assert.throws(()=>planReviewedAl(qa,'2026-11-05T00:00:00.000Z','a'.repeat(64),'{}'));
});
