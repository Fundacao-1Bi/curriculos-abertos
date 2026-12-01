import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ufDetailQuery } from '../src/domain/uf-detail-query';
import { url } from '../src/components/view';

test('territory overview ignores filters and pagination inherited from a referring page', () => {
 const incoming = { publication:'historical', uf:'RR', q:'fotossíntese', stage:'EM', component:'Biologia', page:9, limit:2 };
 const identity = ufDetailQuery(incoming, 'SC');
 assert.deepEqual(identity, { uf:'SC', publication:'historical' });
 assert.equal(incoming.uf,'RR');
 const resolved = ufDetailQuery(identity, 'SC', 'pinned-publication');
 assert.deepEqual(resolved, { uf:'SC', publication:'pinned-publication' });
 const params = new URL(url('/buscar', resolved), 'http://localhost').searchParams;
 assert.equal(params.get('uf'),'SC');
 assert.equal(params.get('publication'),'pinned-publication');
 for (const key of ['q','stage','component','page','limit']) assert.equal(params.has(key),false,key);
});
