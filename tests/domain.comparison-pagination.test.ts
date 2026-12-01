import {test} from 'node:test';
import assert from 'node:assert/strict';
import {comparisonColumnFilters,comparisonSearchFilters} from '../src/domain/comparison-filters';
import {nextPage} from '../src/domain/service';
import {parseQuery, QuerySchema, ResultSchema} from '../src/mcp/contracts';
import {MAX_PAGE, paginationLimit} from '../src/shared/contracts';
import {createElement} from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {Pagination} from '../src/components/view';

test('comparison column pagination retains its UF and edition without sending UI controls to the API',()=>{
 const input={publication:'snapshot-1',ufs:['SP','RJ'],curricula:{SP:'sp-curriculum',RJ:'rj-curriculum'},editions:{SP:'2025'},uf1:'SP',uf2:'RJ',curriculum1:'sp-curriculum',stage:'EF',component:'Língua Portuguesa',q:'ação',page:1,limit:2};
 const clean=comparisonSearchFilters(input);
 assert.equal('ufs' in clean,false);
 assert.equal('uf1' in clean,false);
 const column=comparisonColumnFilters(clean,'snapshot-1','SP',input.curricula,input.editions);
 const next=nextPage(column,'snapshot-1',7);
 assert.ok(next);
 const parsed=parseQuery(new URL(next,'http://localhost').searchParams);
 assert.deepEqual(parsed,{publication:'snapshot-1',uf:'SP',stage:'EF',component:'Língua Portuguesa',q:'ação',curriculum:'sp-curriculum',edition:'2025',page:2,limit:2});
 assert.equal(nextPage(column,'snapshot-1',2),null);
});

test('comparison column links use their own selection and retain common filters',()=>{
 const input={uf1:'SP',uf2:'RJ',curriculum1:'sp-a',stage:'EM',year:'1-3',include_unknown_positions:true};
 assert.deepEqual(comparisonColumnFilters(input,'immutable','RJ',{SP:'sp-a',RJ:'rj-b'}),{
  publication:'immutable',uf:'RJ',curriculum:'rj-b',edition:undefined,stage:'EM',year:'1-3',include_unknown_positions:true,
 });
});

test('pagination across 100000 records emits a URL accepted by API and MCP schemas',()=>{
 const next=nextPage({page:100000,limit:1,uf:'SP',q:'educação'},'snapshot-1',100002);
 assert.ok(next);
 assert.deepEqual(parseQuery(new URL(next,'http://localhost').searchParams),{
  publication:'snapshot-1',uf:'SP',q:'educação',page:100001,limit:1,
 });
});

test('last allowed page never emits an invalid next URL and reports remaining records',()=>{
 assert.equal(nextPage({page:MAX_PAGE,limit:1},'snapshot-1',MAX_PAGE+1),null);
 const warning=paginationLimit(MAX_PAGE,1,MAX_PAGE+1);
 assert.ok(warning);
 assert.equal(warning.returned_through,MAX_PAGE);
 assert.equal(warning.total,MAX_PAGE+1);
 assert.match(warning.message,/refine os filtros/);
 assert.ok(ResultSchema.safeParse({publication:'snapshot-1',data:[],total:MAX_PAGE+1,page:MAX_PAGE,limit:1,next:null,pagination_limit:warning}).success);
 assert.equal(paginationLimit(MAX_PAGE,1,MAX_PAGE),undefined);
 assert.ok(QuerySchema.safeParse({page:MAX_PAGE,limit:1}).success);
 assert.equal(QuerySchema.safeParse({page:MAX_PAGE+1,limit:1}).success,false);
});

test('portal pagination explains the ceiling and retains a valid previous link',()=>{
 const html=renderToStaticMarkup(createElement(Pagination,{total:MAX_PAGE+1,page:MAX_PAGE,limit:1,path:'/buscar',query:{publication:'snapshot-1',uf:'SP',q:'educação'}}));
 assert.match(html,/limite de páginas foi atingido/i);
 assert.match(html,/rel="prev"/);
 assert.doesNotMatch(html,/rel="next"/);
 assert.doesNotMatch(html,/page=1000001/);
});
