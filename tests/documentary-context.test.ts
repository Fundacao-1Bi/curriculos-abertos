import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {documentaryContext} from '../src/domain/documentary-context';
import {DocumentaryContext} from '../src/components/documentary-context';
import type {Learning} from '../src/shared/contracts';

const item:Learning={id:'objective',curriculum_id:'al:curriculum',source_id:'al-source',uf:'AL',code:'EI01EO01',text:'Objetivo',normalized_text:'objetivo',editorial_note:null,kind:'objetivo_aprendizagem',parent_id:null,positions:[{stage:'EI'}],evidence:[],extraction_revision:'test'};
const block:Learning={...item,id:'context',code:null,kind:'secao_normativa',text:'Desdobramento da fonte',evidence:[{source_id:'al-source',page:83,excerpt:'Desdobramento da fonte'}]};

test('context lookup is scoped to the exact publication, source, curriculum, UF, item and printed code',async()=>{
 let sql='',values:unknown[]=[];
 const result=await documentaryContext({query:async (text,params)=>{sql=text;values=params;return {rows:[{payload:block}]};}},'publication-1',item);
 assert.deepEqual(values,['publication-1','al-source','al:curriculum','AL','objective','EI01EO01']);
 for(const predicate of ['c.publication_id=$1','c.source_id=$2','c.curriculum_id=$3','c.uf=$4',"c.kind='secao_normativa'","c.payload->>'context_for_item_id'=$5","c.payload->>'context_for_code'=$6"])assert.ok(sql.includes(predicate));
 assert.deepEqual(result,{items:[block],has_more:false});
 let called=false;assert.deepEqual(await documentaryContext({query:async()=>{called=true;return {rows:[]};}},'p',{...item,code:null}),{items:[],has_more:false});assert.equal(called,false);
});

test('context presentation pins navigation and exposes evidence without calling it a hierarchy',async()=>{
 const many=Array.from({length:51},(_,i)=>({payload:{...block,id:`context-${i}`}}));
 const found=await documentaryContext({query:async()=>({rows:many})},'p',item);
 assert.equal(found.items.length,50);assert.equal(found.has_more,true);
 const html=renderToStaticMarkup(createElement(DocumentaryContext,{items:[{...block,publication_status:'extracted_candidate',editorial_note:'Vínculo requer validação.'}],hasMore:true,publication:'publication-1',sources:[]}));
 assert.match(html,/Contexto no documento/);assert.doesNotMatch(html,/hierarquia/i);assert.match(html,/Desdobramento da fonte/);
 assert.match(html,/aguarda conferência na fonte/);assert.match(html,/Vínculo requer validação/);assert.match(html,/publication=publication-1/);assert.match(html,/Página PDF 83/);assert.match(html,/primeiros 50/);
 assert.equal(renderToStaticMarkup(createElement(DocumentaryContext,{items:[],hasMore:false,publication:'p',sources:[]})),'');
});

test('a review flag on a documentary pointer is preserved when its target is displayed', async () => {
  const blocks = [
    {publication_status: 'extracted_candidate'},
    {extraction_status: 'pending_documentary_review'},
    {technical_validation_status: 'pending_literal_and_documentary_verification'},
    {},
  ].map((status, index) => ({
    ...block, ...status, id: 'section-' + index,
    context_for_item_id: item.id, context_for_code: item.code,
  }));
  const result = await documentaryContext({query: async (_sql, params) => {
    const [publication, source, curriculum, uf, targetId, code] = params;
    assert.equal(publication, 'test-edition');
    return {rows: blocks.filter(entry => entry.source_id === source && entry.curriculum_id === curriculum
      && entry.uf === uf && entry.context_for_item_id === targetId && entry.context_for_code === code)
      .map(payload => ({payload}))};
  }}, 'test-edition', item);
  assert.deepEqual(result.items, blocks);
  for (const [index, entry] of result.items.entries()) {
    const html = renderToStaticMarkup(createElement(DocumentaryContext, {
      items: [entry], hasMore: false, publication: 'test-edition', sources: [],
    }));
    assert.equal(html.includes('aguarda conferência na fonte'), index < 3);
    assert.ok(html.includes('/aprendizagens/' + entry.id + '?publication=test-edition'));
    assert.match(html, /Página PDF 83/);
  }
});
