import assert from 'node:assert/strict';
import test from 'node:test';
import { alignComparison } from '../src/domain/aligned-comparison';
import type { Position, UF } from '../src/shared/contracts';

const position: Position = { stage: 'EF', component: 'Língua Portuguesa', years: [6] };
const locals = [
  { id: 'sp-01', uf: 'SP' as const, code: 'EF06LP01', source_id: 'sp' },
  { id: 'sp-03b', uf: 'SP' as const, code: 'EF06LP03B', source_id: 'sp' },
  { id: 'sp-03a', uf: 'SP' as const, code: 'EF06LP03A', source_id: 'sp' },
  { id: 'df-02', uf: 'DF' as const, code: 'EF06LP02', source_id: 'df' },
  { id: 'df-03', uf: 'DF' as const, code: 'DF-07', source_id: 'df' },
  { id: 'df-04', uf: 'DF' as const, code: 'EF06LP04', source_id: 'df' },
  { id: 'df-05', uf: 'DF' as const, code: null, source_id: 'df' },
];
const link = (local_id: string, origin = 'declaracao_fonte', publication_status = 'candidate_pending') =>
  ({ local_id, origin, publication_status, relation_id: 'relation-' + local_id });
const reference = (code: string | null, links: ReturnType<typeof link>[]) =>
  ({ id: code ? 'br-' + code : 'br-uncoded', code, positions: [position], links });
const references = [
  reference('EF06LP03', [link('sp-03a'), link('sp-03b'), link('df-03', 'interpretacao_editorial')]),
  reference('EF06LP01', [link('sp-01')]),
  reference('EF06LP02', [link('df-02')]),
  reference('EF06LP04', [link('df-04', 'sugestao_automatica')]),
  reference(null, [link('df-05', 'declaracao_fonte', 'rejected')]),
];

const context = {
  references, locals, ufs: ['SP', 'DF'] as UF[], matches: null,
  isCovered: (uf: UF) => uf === 'SP', query: { page: 1, limit: 25 },
};

test('alinha pela referência nacional e conserva desdobramentos, lacunas e vínculos pendentes', () => {
  const { rows, summary, localsWithoutLinks } = alignComparison(context);

  assert.deepEqual(rows.map(row => row.national.code), ['EF06LP01', 'EF06LP02', 'EF06LP03', 'EF06LP04']);
  assert.equal(rows[0].cells[1].status, 'dados_insuficientes');
  assert.equal(rows[1].cells[0].status, 'nenhuma_correspondencia_localizada');
  assert.deepEqual(rows[2].cells[0].links.map(item => item.local_id), ['sp-03a', 'sp-03b']);
  assert.equal(rows[2].cells[1].status, 'correspondencia_interpretativa');
  assert.equal(rows[3].cells[1].status, 'candidata_pendente');
  assert.equal(summary.total, 4);
  assert.deepEqual(summary.presence.map(group => [group.key, group.count]), [['DF,SP', 1], ['DF', 1], ['SP', 1], ['pendente', 1]]);
  assert.deepEqual(localsWithoutLinks.map(item => item.id), ['df-05']);
});

test('página, ordem das UFs e filtros dos gráficos conservam contagens do recorte', () => {
  const initial = alignComparison(context);
  const second = alignComparison({ ...context, ufs: ['DF', 'SP'], query: { page: 2, limit: 2 } });
  const onlyShared = alignComparison({ ...context, query: { page: 1, limit: 10, presence: 'DF,SP' } });

  assert.deepEqual(second.summary, initial.summary);
  assert.deepEqual(second.rows.map(row => row.national.code), ['EF06LP03', 'EF06LP04']);
  assert.deepEqual(second.rows[0].cells.map(cell => cell.uf), ['DF', 'SP']);
  assert.deepEqual(onlyShared.summary, initial.summary);
  assert.equal(onlyShared.total, 1);
  assert.equal(onlyShared.rows[0].national.code, 'EF06LP03');
});

test('um tema encontrado só na redação de uma UF mantém as redações da mesma referência', () => {
  const result = alignComparison({ ...context, matches: new Set(['df-03']) });

  assert.equal(result.summary.total, 1);
  assert.deepEqual(result.rows[0].cells.map(cell => cell.links.length), [2, 1]);
});

test('referência nacional sem código pode ser consultada sem promover um vínculo rejeitado', () => {
  const result = alignComparison({ ...context, matches: new Set(['br-uncoded']),
    query: { ...context.query, nationalId: 'br-uncoded' } });

  assert.equal(result.summary.total, 1);
  assert.equal(result.rows[0].national.code, null);
  assert.equal(result.rows[0].presence, 'pendente');
  assert.deepEqual(result.rows[0].cells.map(cell => cell.links.length), [0, 0]);
  assert.deepEqual(result.localsWithoutLinks, []);
});

test('combinações de três UFs são disjuntas, mesmo com múltiplos vínculos por referência', () => {
  const result = alignComparison({ ...context, ufs: ['SP', 'MG', 'DF'],
    locals: [...locals, { id: 'mg-03', uf: 'MG', code: 'EF06LP03MG', source_id: 'mg' }],
    references: [{ ...references[0], links: [...references[0].links, link('mg-03')] }, ...references.slice(1)] });

  assert.equal(result.summary.presence[0].key, 'DF,MG,SP');
  assert.equal(result.summary.presence[0].count, 1);
  assert.equal(result.summary.presence.reduce((total, row) => total + row.count, 0), result.summary.total);
  assert.equal(result.summary.groups.reduce((total, row) => total + row.count, 0), result.summary.total);
  assert.equal(result.summary.groups.reduce((total, row) => total + row.shared, 0),
    result.summary.presence.find(category => category.ufs.length === 3)?.count ?? 0);
});
