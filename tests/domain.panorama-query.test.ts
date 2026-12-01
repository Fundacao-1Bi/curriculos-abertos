import { test } from 'node:test';
import assert from 'node:assert/strict';
import { panoramaPageQuery, panoramaHiddenFilters } from '../src/domain/panorama-query';

test('a paginação da matriz não desloca a prévia local de cada UF', () => {
 const matrix = { publication:'historical', page:7, limit:5, stage:'EF', component:'Ciências', q:'água' };
 const result = panoramaPageQuery(matrix);
 assert.equal(result.page,1);
 assert.equal(matrix.page,7);
 assert.equal(result.publication,'historical');
 assert.equal(result.component,'Ciências');
 assert.equal(result.limit,5);
});

test('alterar a relação preserva o recorte e não envia duplicatas nem página anterior', () => {
 const query = panoramaPageQuery({ publication:'historical', page:9, stage:'EF', component:'Ciências', include_unknown_positions:'true', relation_type:'ampliacao', q:'água' });
 const form = new URLSearchParams(panoramaHiddenFilters(query));
 form.set('publication','historical');
 form.set('relation_type','desdobramento');
 assert.equal(form.get('stage'),'EF');
 assert.equal(form.get('component'),'Ciências');
 assert.equal(form.get('q'),'água');
 assert.equal(form.get('include_unknown_positions'),'true');
 assert.equal(form.get('publication'),'historical');
 assert.equal(form.get('relation_type'),'desdobramento');
 assert.equal(form.has('page'),false);
 assert.deepEqual(form.getAll('publication'),['historical']);
 assert.deepEqual(form.getAll('relation_type'),['desdobramento']);
});
