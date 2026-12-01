import test from 'node:test';
import assert from 'node:assert/strict';
import {itemFilter} from '../src/domain/service';

test('grupo etário desconhecido exige opção explícita e ambos os rótulos ausentes',()=>{
 const base={stage:'EI',age_group:'Bebês'};
 const normal=itemFilter(base,'pub');
 const optFalse=itemFilter({...base,include_unknown_positions:false},'pub');
 const opted=itemFilter({...base,include_unknown_positions:true},'pub');
 assert.equal(normal.where,optFalse.where);
 assert.doesNotMatch(normal.where,/jsonb_array_length\(i\.positions\)=0/);
 assert.doesNotMatch(normal.where,/='' AND .*=''/);
 assert.match(opted.where,/p->>'age_group'.*='' AND .*p->>'age_label'.*=''/);
 assert.match(opted.where,/jsonb_array_length\(i\.positions\)=0/);
 assert.match(opted.where,/sx\.payload->'stages' @> \$\d+::jsonb/);
 assert.ok(opted.values.includes('bebes'));
 assert.ok(opted.values.includes('["EI"]'));
 // Area/period cannot be inferred from source metadata, even with opt-in.
 assert.doesNotMatch(itemFilter({...base,area:'Artes',include_unknown_positions:true},'pub').where,/jsonb_array_length\(i\.positions\)=0/);
 assert.doesNotMatch(itemFilter({...base,period:'anual',include_unknown_positions:true},'pub').where,/jsonb_array_length\(i\.positions\)=0/);
});
