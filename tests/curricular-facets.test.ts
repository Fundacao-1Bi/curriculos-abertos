import { strict as assert } from 'node:assert';
import { test } from 'node:test';

import { componentCondition, namedFacetCondition } from '../src/domain/facet-predicates';
import {
  buildFacetOptions, choicesInScope, facetLabel, facetValueMatches, findFacetOption, searchFacetChoices,
  type FacetPosition,
} from '../src/shared/curricular-facets';

function position(overrides: Partial<FacetPosition>): FacetPosition {
  return {
    uf: 'SP', stage: 'EF', curriculum: 'sp-curriculo', edition: null, component: null,
    area: null, age_group: null, age_label: null, years: [], ...overrides,
  };
}

const options = buildFacetOptions([
  position({ component: 'Língua Portuguesa', years: [6, 7] }),
  position({ uf: 'DF', curriculum: 'df-antigo', edition: '2014', component: 'Matemática', years: [1] }),
  position({ uf: 'DF', curriculum: 'df-atual', edition: '2018', component: 'Língua Portuguesa', years: [8] }),
  position({ stage: 'EM', area: 'Linguagens e suas Tecnologias', component: 'Arte', years: [2] }),
  position({ stage: 'EI', component: 'Escuta, fala, pensamento e imaginação', age_group: 'GRUPO 1 (BEBÊS DE ZERO A 1 ANO E 6 MESES)' }),
  position({ stage: 'EI', component: 'ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO.', age_group: 'Bebês' }),
  position({ stage: 'EI', component: 'Traços, Sons, Formas e Cores', age_label: 'Crianças pequenas (4 anos)' }),
  position({ stage: 'EI', component: 'ESPAÇOS, TEMPOS, QUANTIDADES' }),
  position({ stage: 'EI', component: 'Computação' }),
]);

test('the published vocabulary supports exact aliases in query interpretation and prefixes in the selector', () => {
  const fundamental = { stage: 'EF', ufs: ['SP'] };
  for (const term of ['português', 'portugues', 'Língua Portuguesa', 'LP']) {
    assert.equal(findFacetOption(options, 'component', term, fundamental)?.value, 'componente:lingua-portuguesa');
  }
  assert.equal(findFacetOption(options, 'component', 'port', fundamental), undefined);
  const childhood = choicesInScope(options, 'component', { stage: 'EI', ufs: ['SP'] });
  assert.deepEqual(searchFacetChoices(childhood, 'escuta').map(choice => choice.label), ['Escuta, fala, pensamento e imaginação']);
  assert.equal(childhood.find(choice => choice.label === 'Computação')?.value, 'componente:computacao');
  assert.equal(childhood.find(choice => choice.label === 'Espaços, tempos, quantidades')?.value, 'campo:espacos-tempos-quantidades');
});

test('facet options follow the stage, state and selected curriculum or edition', () => {
  const scope = { stage: 'EF', ufs: ['SP', 'DF'], curricula: { DF: 'df-atual' } };
  assert.deepEqual(choicesInScope(options, 'year', scope).map(choice => choice.value), ['6', '7', '8']);
  assert.deepEqual(choicesInScope(options, 'year', { ...scope, curricula: undefined, editions: { DF: '2014' } }).map(choice => choice.value), ['1', '6', '7']);
  assert.deepEqual(choicesInScope(options, 'year', { stage: 'EM' }).map(choice => choice.label), ['2ª série']);
  assert.deepEqual(choicesInScope(options, 'age_group', { stage: 'EI' }).map(choice => choice.label), ['Bebês', 'Crianças pequenas']);
  assert.deepEqual(choicesInScope(options, 'area', { stage: 'EF' }), []);
});

test('canonical source spellings are scoped without conflating a field, area and component', () => {
  assert.ok(facetValueMatches('component', 'Traços, Sons, Formas e Cores', 'campo:tracos-sons-cores-e-formas', 'EI'));
  assert.ok(!facetValueMatches('component', 'ESPAÇOS, TEMPOS, QUANTIDADES', 'campo:espacos-tempos-quantidades-relacoes-e-transformacoes', 'EI'));
  assert.ok(!facetValueMatches('age_group', 'Bebês e crianças bem pequenas', 'faixa:bebes', 'EI'));
  assert.equal(facetLabel('component', 'campo:escuta-fala-pensamento-e-imaginacao'), 'Escuta, fala, pensamento e imaginação');
  assert.equal(facetLabel('year', '6-9'), '6º ao 9º ano');
});

test('canonical SQL matches raw spelling variants and preserves legacy exact bindings', () => {
  const values: unknown[] = [];
  const bind = (value: unknown) => '$' + values.push(value);
  assert.match(componentCondition('campo:tracos-sons-cores-e-formas', bind), /p->>'stage'='EI'/);
  assert.deepEqual(values[0], ['tracos-sons-cores-e-formas', 'tracos-sons-formas-e-cores']);
  assert.match(componentCondition('Língua Portuguesa', bind), /p->>'area'/);
  assert.equal(values[1], 'lingua portuguesa');
  assert.doesNotMatch(componentCondition('componente:lingua-portuguesa', bind), /p->>'area'/);
  assert.match(namedFacetCondition('age_group', 'faixa:bebes', bind, true), /OR \(btrim/);
  assert.equal(typeof values[3], 'string');
});
