import assert from 'node:assert/strict';
import test from 'node:test';
import {publicationShareUrl} from '../src/shared/share-url';

test('shared address pins the rendered publication and keeps the full recorte', () => {
 const shared=new URL(publicationShareUrl('https://example.org/buscar?q=educa%C3%A7%C3%A3o&uf=SP&uf=RJ&page=2#resultados','ca-2026'));
 assert.equal(shared.searchParams.get('publication'),'ca-2026');
 assert.deepEqual(shared.searchParams.getAll('uf'),['SP','RJ']);
 assert.equal(shared.searchParams.get('q'),'educação');
 assert.equal(shared.searchParams.get('page'),'2');
 assert.equal(shared.hash,'#resultados');
});

test('an existing or duplicated publication is replaced by the rendered identity', () => {
 const shared=new URL(publicationShareUrl('https://example.org/comparar?publication=old&uf1=DF&publication=other&uf2=SC','ca-new'));
 assert.deepEqual(shared.searchParams.getAll('publication'),['ca-new']);
 assert.equal(shared.searchParams.get('uf1'),'DF');
 assert.equal(shared.searchParams.get('uf2'),'SC');
});
