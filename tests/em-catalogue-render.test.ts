import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { pool } from '../src/db/client';
import { listUfs } from '../src/domain/service';
import EnsinoMedio from '../src/app/ensino-medio/page';

test('EM entry reads the same publication and presents scoped counts without asserting FGB acceptance',async()=>{
 const calls:{sql:string;values:unknown[]}[]=[];
 const published='isolated-cumulative-publication';
 const source=(id:string,uf:string,stages:string[])=>({id,uf,stages,sha256:'a'.repeat(64),official_url:'https://example.org/document'});
 const mocked=mock.method(pool,'query',async(query:unknown,values:unknown[]=[])=>{
  const sql=typeof query==='string'?query:String((query as {text:string}).text);
  calls.push({sql,values});
  if(sql.includes('publication_visibility'))return{rows:[[published]],rowCount:1};
  if(sql.includes('count(*)::int item_count FROM items i')){
   assert.equal(values[0],published);
   assert.ok(values.includes('EM'));
   return{rows:[{uf:'CE',item_count:3},{uf:'SP',item_count:2}],rowCount:2};
  }
  if(sql.includes('publication_coverage'))return{rows:[],rowCount:0};
  if(sql.includes('SELECT payload FROM sources'))return{rows:[
   {payload:source('ce-mixed','CE',['EI','EF','EM'])},
   {payload:source('ce-ef','CE',['EF'])},
   {payload:source('sp-em','SP',['EM'])},
  ],rowCount:3};
  if(sql.includes("payload->'content_identity'"))return{rows:[{content_identity:null}],rowCount:1};
  if(sql.includes('public.curriculum_catalogue_eligible')){
   assert.equal(values[0],published);
   return{rows:[
    {uf:'CE',source_id:'ce-mixed',kind:'habilidade',item_count:2,stages:['EF','EM']},
    {uf:'CE',source_id:'ce-ef',kind:'habilidade',item_count:8,stages:['EF']},
    {uf:'SP',source_id:'sp-em',kind:'habilidade',item_count:1,stages:['EM']},
    {uf:'PA',source_id:'fonte-ausente',kind:'habilidade',item_count:12,stages:['EM']},
   ],rowCount:4};
  }
  throw Error('Unexpected query in isolated catalogue test: '+sql);
 });
 try{
  const result=await listUfs({publication:published,stage:'EM'});
  assert.equal(result.publication,published);
  assert.equal(result.data.length,27);
  assert.equal(result.data.find(row=>row.uf==='CE')?.source_count,1);
  assert.equal(result.data.find(row=>row.uf==='CE')?.item_count,3);
  assert.equal(result.data.find(row=>row.uf==='CE')?.learning_item_count,2);
  assert.equal(result.data.find(row=>row.uf==='CE')?.ready,false);
  assert.deepEqual(result.data.find(row=>row.uf==='CE')?.stages,['EM']);
  assert.equal(result.data.find(row=>row.uf==='AP')?.learning_item_count,0);
  const element=await EnsinoMedio({searchParams:Promise.resolve({publication:published,stage:'EI'})});
  const html=renderToStaticMarkup(element);
  assert.match(html,/2 \/ 27/);
  assert.match(html,/5<\/strong><span>registros de Ensino Médio/);
  assert.match(html,/A cobertura de componentes e séries varia entre as UFs/);
  assert.equal((html.match(/class="uf-card"/g)??[]).length,27);
  assert.match(html,/publication=isolated-cumulative-publication&amp;stage=EM&amp;uf=AP/);
  assert.match(html,/name="stage" value="EM"/);
  assert.doesNotMatch(html,/stage=EI/);
  assert.ok(calls.length>0);
 }finally{mocked.mock.restore();}
});
