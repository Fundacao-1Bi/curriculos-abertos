import {test} from 'node:test';
import assert from 'node:assert/strict';
import {lstatSync} from 'node:fs';
import {mkdir,mkdtemp,rename,rm,rmdir,symlink} from 'node:fs/promises';
import {resolve} from 'node:path';
import {assertReviewedLogicalBundleRoot,type ReviewedLogicalBundleRoot} from '../src/domain/logical-bundle-root';
import {releaseCheckerArgs} from '../src/domain/ingestion-update';

test('reviewed root rejects replacement, aliases and paths outside workspace',async()=>{
 await mkdir('var',{recursive:true});const workspace=await mkdtemp(resolve('var','logical-pin-test-'));
 try{
  const root=resolve(workspace,'bundles');await mkdir(root);const stat=lstatSync(root,{bigint:true});
  const pin:ReviewedLogicalBundleRoot={path:root,device:String(stat.dev),inode:String(stat.ino)};
  assert.equal(assertReviewedLogicalBundleRoot(workspace,pin),root);
  for(const bad of [{...pin,device:'0'},{...pin,inode:'0'},{...pin,path:workspace},{...pin,path:resolve(workspace,'..')},{...pin,path:'relative'}])assert.throws(()=>assertReviewedLogicalBundleRoot(workspace,bad));
  const old=resolve(workspace,'old');await rename(root,old);await mkdir(root);
  assert.throws(()=>assertReviewedLogicalBundleRoot(workspace,pin));
  await rmdir(root);await symlink(old,root,'dir');assert.throws(()=>assertReviewedLogicalBundleRoot(workspace,pin));
 }finally{await rm(workspace,{recursive:true,force:true});}
});

test('checker args retain legacy defaults and add only explicit logical root',()=>{
 assert.deepEqual(releaseCheckerArgs('candidate.json','out.json'),['pipeline/release_check.py','--bundle','candidate.json','--output','out.json','--json']);
 assert.deepEqual(releaseCheckerArgs('candidate.json','out.json','receipts','private'),['pipeline/release_check.py','--bundle','candidate.json','--output','out.json','--json','--reconciliation-root','receipts','--logical-bundle-root','private']);
});
