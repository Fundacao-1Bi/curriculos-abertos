import {test} from 'node:test';
import assert from 'node:assert/strict';
import {verifyAMTransactionOCR} from '../src/domain/ingestion-ocr-guard';

const source={id:'am-rca-em'},pin='a'.repeat(64);
test('AM transaction guard leaves an unrelated existing area skill unchanged',async()=>{
 const rows=[{payload:{id:'area-skill',source_id:'am-rca-em',kind:'habilidade',evidence:[]},changed:false}];
 const proof=await verifyAMTransactionOCR(source,rows,pin);
 assert.equal(proof.source_item_count,1);assert.deepEqual(proof.checked_item_ids,[]);assert.equal(proof.raw_artifact_sha256,pin);
});
test('AM objective cannot omit its method or geometry attestation',async()=>{
 const rows=[{payload:{id:'ca:am-rca-em:section:am-em-p176-r1-biologia',structural_key:'am-em-p176-r1-biologia',source_id:'am-rca-em',kind:'objetivo_aprendizagem',evidence:[]},changed:true}];
 await assert.rejects(()=>verifyAMTransactionOCR(source,rows,pin),error=>error instanceof Error&&'code'in error&&error.code==='OCR_PROOF_INVALID');
});
test('transaction guard refuses duplicate, foreign, or unpinned input',async()=>{
 const row={payload:{id:'area-skill',source_id:'am-rca-em',kind:'habilidade',evidence:[]},changed:false};
 await assert.rejects(()=>verifyAMTransactionOCR(source,[row,row],pin));
 await assert.rejects(()=>verifyAMTransactionOCR(source,[{...row,payload:{...row.payload,source_id:'other'}}],pin));
 await assert.rejects(()=>verifyAMTransactionOCR(source,[row],'not-a-hash'));
});
test('changed AM content cannot evade review by removing every optional OCR marker',async()=>{
 const payload={id:'new-id',source_id:'am-rca-em',kind:'habilidade',evidence:[]};
 await assert.rejects(()=>verifyAMTransactionOCR(source,[{payload,changed:true}],pin),error=>error instanceof Error&&'code'in error&&error.code==='OCR_PROOF_INVALID');
});
test('canonical input proof is stable across key ordering',async()=>{
 const a={payload:{id:'existing',source_id:'am-rca-em',kind:'habilidade',evidence:[]},changed:false};
 const b={changed:false,payload:{evidence:[],kind:'habilidade',source_id:'am-rca-em',id:'existing'}};
 const first=await verifyAMTransactionOCR(source,[a],pin),second=await verifyAMTransactionOCR(source,[b],pin);
 assert.equal(first.input_sha256,second.input_sha256);
});
