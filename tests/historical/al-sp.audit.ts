import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {invokePreparedHarness} from '../../scripts/qa-sp-replay';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {documentaryContext} from '../../src/domain/documentary-context';
import {DocumentaryContext} from '../../src/components/documentary-context';
import type {Learning} from '../../src/shared/contracts';

const evidenceRoot = resolve(process.env.QA_EVIDENCE_ROOT ?? '.');

test('AL review draft pointers match the reader and render with their pending status',async()=>{
 const bytes=readFileSync(resolve(evidenceRoot, 'docs/evidence/source-audit-al-ei-progressive-20261105/p83-schema-context-delta-draft-v2-20261105.json'));
 assert.equal(createHash('sha256').update(bytes).digest('hex'),'033257afe4a54bd6eed580e1580695e08fa344214fbcb5f364909630fe5bf9ee');
 const draft=JSON.parse(bytes.toString('utf8')) as {new_context_items:{postimage:Learning & {context_for_item_id:string;context_for_code:string}}[]};
 assert.equal(draft.new_context_items.length,3);
 for(const {postimage:block} of draft.new_context_items){
  const target:Learning={...block,id:block.context_for_item_id,code:block.context_for_code,kind:'objetivo_aprendizagem'};
  let calls=0;
  const result=await documentaryContext({query:async (_sql,values)=>{
   calls++;
   assert.deepEqual(values,['private-review-publication',target.source_id,target.curriculum_id,target.uf,target.id,target.code]);
   return {rows:[{payload:block}]};
  }},'private-review-publication',target);
  assert.equal(calls,1);assert.deepEqual(result.items,[block]);assert.equal(result.has_more,false);
  const html=renderToStaticMarkup(createElement(DocumentaryContext,{items:result.items,hasMore:false,publication:'private-review-publication',sources:[]}));
  assert.match(html,/aguarda conferência na fonte/);
  assert.ok(html.includes('publication=private-review-publication'));
  assert.ok(html.includes('Página PDF 83'));
 }
});

test('explicit prepared entry verifies the original SP harness and resolves its exact path', () => {
  const initialDirectory = process.cwd();
  try {
    process.chdir(evidenceRoot);
    const calls: string[] = [];
    invokePreparedHarness(path => calls.push(path));
    assert.deepEqual(calls, ['var/qa-prepared-sp-candidate-runner.ts']);
  } finally {
    process.chdir(initialDirectory);
  }
});
