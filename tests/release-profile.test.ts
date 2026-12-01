import {test} from 'node:test';
import assert from 'node:assert/strict';
import {deliveryProfile,documentaryReportApproved,negativeReportApproved,evidenceRequired} from '../scripts/release-check';

const progressive=()=>({publication:'isolated-publication',profile:'progressive',passed:true,acceptance_level:'progressive_beta',integral_acceptance:false,ufs_progressive_ready:27,ufs_required:27,checks:[{id:'core-content',status:'passed'}]});

test('progressive acceptance requires the national nucleus and cannot reuse an integral or partial result',()=>{
 assert.equal(deliveryProfile(),'progressive');
 assert.equal(deliveryProfile('integral'),'integral');
 assert.throws(()=>deliveryProfile('anything'),/Perfil de entrega inválido/);
 assert.equal(documentaryReportApproved(progressive(),'progressive'),true);
 for(const mutation of [{ufs_progressive_ready:1},{profile:'integral'},{integral_acceptance:true},{checks:[{id:'core-content',status:'failed'}]},{checks:[]},{publication:null},{acceptance_level:'available'}]){
  assert.equal(documentaryReportApproved({...progressive(),...mutation},'progressive'),false,JSON.stringify(mutation));
 }
 assert.equal(documentaryReportApproved(progressive(),'integral'),false);
 assert.equal(documentaryReportApproved({publication:'legacy',passed:true,checks:[{status:'passed'}]},'integral'),true);
});

test('a progressive negative control must prove an actual isolated rejection under the same profile',()=>{
 const negative={profile:'progressive',passed:true,fixture_isolated:true,published_data_modified:false,baseline_passed:true,mutated_passed:false,baseline_sha256:'a'.repeat(64),mutated_sha256:'b'.repeat(64),newly_missing_scope:[{uf:'SP',stage:'EF',component:'Matemática'}]};
 assert.equal(negativeReportApproved(negative,'progressive'),true);
 assert.equal(negativeReportApproved(negative,'integral'),false);
 for(const mutation of [{profile:'integral'},{mutated_passed:true},{published_data_modified:true},{baseline_passed:false},{newly_missing_scope:[]},{mutated_sha256:negative.baseline_sha256}]){
  assert.equal(negativeReportApproved({...negative,...mutation},'progressive'),false,JSON.stringify(mutation));
 }
});

test('beta defers whole-catalog URL monitoring while keeping data and runtime gates mandatory',()=>{
 assert.equal(evidenceRequired('sources','progressive'),false);
 assert.equal(evidenceRequired('sources','integral'),true);
 for(const kind of ['data','negative','api','mcp','tests','production','recovery','audit','unmapped'])assert.equal(evidenceRequired(kind,'progressive'),true,kind);
});
