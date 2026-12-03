import assert from 'node:assert/strict';
import test from 'node:test';
import type { UF } from '../src/shared/contracts';
import { codeVersion, versionEvidence } from '../src/domain/state-versions';

test('preserves code bases and classifies whole local identifiers with the state conventions', () => {
  const reference = 'EF06MA01';
  assert.equal(codeVersion(reference, 'ef06ma01', 'SC'), 'base');
  for (const [uf, code] of [
    ['PE', 'EF06MA01PE'], ['PE', 'EF06MA01APE'], ['GO', 'GO-EF06MA01'],
    ['GO', 'EF06MA01-B'], ['MG', 'EF06MA01B'], ['MG', 'EF06MA01AP2'],
    ['ES', 'EF06MA01-01/ES'], ['ES', 'EF06MA01‐ES'], ['MS', 'MS.EF06MA01.s.01'],
    ['RS', 'EF06MA01RS-1'], ['PI', 'EF06MA01.1PI'], ['RJ', 'EF06MA01.RJ'],
  ] as const) assert.equal(codeVersion(reference, code, uf), 'variants', code);
  for (const [national, uf, code] of [
    ['EM13CNT101', 'PE', 'EM13CNT101QUI01PE'], ['EM13CNT101', 'PE', 'EM13CNT101FIS01PE(a)'],
    ['EM13LP02', 'PE', 'EM13LP02PEb'], ['EM13CNT301', 'PE', 'EM13CNT301BIO13PE-a'],
    ['EI01CG01', 'RO', 'RO.EI01CG01.d.01'], ['EI03ET06', 'RO', 'RO.EI03ET06.d01'],
    ['EF05LP15', 'GO', 'EF05LP15-A/B'], ['EF69AR13', 'MG', 'EF69AR13MGP2'],
  ] as const) assert.equal(codeVersion(national, code, uf), 'variants', code);
});

test('ordinary text, multiple codes, a longer numeric code and another UF cannot create a code association', () => {
  const reference = 'EF06MA01';
  for (const [uf, code] of [
    ['PE', 'EF06MA01RJ'], ['PE', 'EF06MA010'], ['PE', 'EF06MA010PE'], ['PE', 'EF06MA01*'],
    ['PE', 'EF06MA01EF06MA02PE'], ['RJ', 'EF06MA01Interpretar'], ['PE', 'ver EF06MA01'],
    ['PE', 'RJ-EF06MA01'], ['PE', 'EF06MA01/EF06MA02'], ['DF', null],
  ] satisfies [UF, string | null][]) assert.equal(codeVersion(reference, code, uf), null, code ?? 'sem código');
  assert.equal(codeVersion('EM13LP19', 'EM13LP19/2,3', 'PB'), null);
  assert.equal(codeVersion('EM13LP10', 'MS.EM13LP104', 'MS'), null);
});

test('classification retains the origin of explicit adaptations and keeps generic or rejected links distinct', () => {
  const documented = {origin: 'declaracao_fonte', rejected: false};
  const adaptation = {...documented, type: 'desdobramento'};
  const related = {...documented, type: 'sobreposicao_parcial'};
  assert.deepEqual(versionEvidence('EF06MA01', 'EF06MA01PE', 'PE', []), {kind: 'variants', status: null});
  assert.deepEqual(versionEvidence(null, null, 'SP', [adaptation]), {kind: 'variants', status: 'correspondencia_documentada'});
  assert.deepEqual(versionEvidence('EF06MA01', 'LOCAL04', 'SP', [related]), {kind: 'related', status: 'correspondencia_documentada'});
  assert.equal(versionEvidence('EF06MA01', 'EF06MA01PE', 'PE', [{...adaptation, rejected: true}]), null);
});
