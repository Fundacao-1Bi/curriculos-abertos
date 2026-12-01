import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { learningDetailQueries } from '../src/domain/learning-detail-query';
import { Pagination, url } from '../src/components/view';

test('item evidence and relations use the pinned publication without inherited search filters', () => {
 const input = { publication: 'old-query', uf: 'SP', q: 'fotossíntese', stage: 'EM', edition: '2025', relation_type: 'ampliacao', page: 3, relation_page: '2' };
 const result = learningDetailQueries(input, 'snapshot-fixed', 'item-1');
 assert.deepEqual(result.relations, { publication: 'snapshot-fixed', item_id: 'item-1', limit: 100, page: 2 });
 assert.deepEqual(result.sources, { publication: 'snapshot-fixed' });
 assert.equal(result.searchContext.publication, 'snapshot-fixed');
 assert.equal(result.searchContext.q, 'fotossíntese');
 assert.equal(result.searchContext.page, 3);
 assert.equal('relation_page' in result.searchContext, false);
 assert.equal(new URL(url('/buscar', result.searchContext), 'http://localhost').searchParams.has('relation_page'), false);
});

test('relation pagination keeps the pinned version and the return-search context', () => {
 const input = { publication: 'snapshot-fixed', q: 'água', page: 3, relation_page: '2' };
 const result = learningDetailQueries(input, 'snapshot-fixed', 'item-1');
 const html = renderToStaticMarkup(createElement(Pagination, { total: 250, page: 2, limit: 100, path: '/aprendizagens/item-1', query: { ...result.searchContext, relation_page: input.relation_page }, pageKey: 'relation_page' }));
 assert.match(html, /publication=snapshot-fixed/);
 assert.match(html, /page=3/);
 assert.match(html, /relation_page=1/);
 assert.match(html, /relation_page=3/);
});
