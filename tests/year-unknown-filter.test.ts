import {after,test} from 'node:test';
import assert from 'node:assert/strict';
import {itemFilter} from '../src/domain/service';
import {pool} from '../src/db/client';

after(()=>pool.end());

test('a busca por ano inclui array vazio somente quando posições desconhecidas são solicitadas',()=>{
 const strict=itemFilter({stage:'EF',year:'7'},'publication');
 const opted=itemFilter({stage:'EF',year:'7',include_unknown_positions:true},'publication');
 assert.doesNotMatch(strict.where,/p->'years'='\[\]'::jsonb/);
 assert.match(opted.where,/p->'years'='\[\]'::jsonb/);
 assert.ok(opted.values.some(value=>Array.isArray(value)&&value.length===1&&value[0]==='7'));
});
