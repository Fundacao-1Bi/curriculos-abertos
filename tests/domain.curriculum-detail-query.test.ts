import { test } from 'node:test';
import assert from 'node:assert/strict';
import { curriculumDetailQueries } from '../src/domain/curriculum-detail-query';
import { url } from '../src/components/view';

test('curriculum identity and preview ignore unrelated referring search filters', () => {
 const input = { publication: 'old-edition', uf: 'PB', q: 'fotossíntese', component: 'Biologia', stage: 'EM', edition: '2022', page: 9, parent_id: 'other' };
 assert.deepEqual(curriculumDetailQueries(input, 'curriculum-sp').identity, { publication: 'old-edition' });
 const resolved = curriculumDetailQueries(input, 'curriculum-sp', 'pinned-snapshot');
 assert.deepEqual(resolved.scope, { publication: 'pinned-snapshot', curriculum: 'curriculum-sp' });
 const params = new URL(url('/buscar', resolved.scope), 'http://localhost').searchParams;
 assert.equal(params.get('publication'), 'pinned-snapshot');
 assert.equal(params.get('curriculum'), 'curriculum-sp');
 for (const name of ['uf','q','component','stage','edition','page','parent_id']) assert.equal(params.has(name), false, name);
});

test('a specific structure link adds its own stage and component', () => {
 const { scope } = curriculumDetailQueries({}, 'curriculum-sp', 'snapshot');
 const params = new URL(url('/buscar', { ...scope, stage: 'EI', component: 'Corpo' }), 'http://localhost').searchParams;
 assert.equal(params.get('publication'), 'snapshot');
 assert.equal(params.get('stage'), 'EI');
 assert.equal(params.get('component'), 'Corpo');
});
