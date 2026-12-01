import { test } from 'node:test';
import assert from 'node:assert/strict';
import type { Source } from '../src/shared/contracts';
import { catalogueStage, catalogueSources } from '../src/domain/uf-catalogue';
import { itemFilter } from '../src/domain/service';

test('catalogue stage filters mixed sources without changing the cumulative inventory',()=>{
 const sources=[
  {id:'mixed',uf:'CE',stages:['EI','EF','EM']},
  {id:'fundamental',uf:'CE',stages:['EF']},
  {id:'medio',uf:'SP',stages:['EM']},
 ] as Source[];
 const before=structuredClone(sources);
 const em=catalogueSources(sources,'EM');
 assert.deepEqual([...em.counts],[['CE',1],['SP',1]]);
 assert.deepEqual([...em.stages.get('CE')!],['EM']);
 assert.equal(catalogueSources(sources).counts.get('CE'),2);
 assert.deepEqual(sources,before);
});

test('EM catalogue item counts require an actual EM position and keep publication binding',()=>{
 assert.equal(catalogueStage(undefined),undefined);
 assert.equal(catalogueStage('EM'),'EM');
 assert.throws(()=>catalogueStage('unknown'),/Etapa/);
 const filter=itemFilter({stage:catalogueStage('EM')},'same-cumulative-publication');
 assert.equal(filter.values[0],'same-cumulative-publication');
 assert.match(filter.where,/p->>'stage'=\$\d+/);
 assert.ok(filter.values.includes('EM'));
 assert.doesNotMatch(filter.where,/jsonb_array_length\(i\.positions\)=0/);
});
