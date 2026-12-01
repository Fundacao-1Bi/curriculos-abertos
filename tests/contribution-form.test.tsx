import test from 'node:test';
import assert from 'node:assert/strict';
import {renderToStaticMarkup} from 'react-dom/server';
import {ContributionForm} from '../src/components/actions';
import {contributionPayload} from '../src/shared/contribution-form';
import {ContributionSchema} from '../src/mcp/contracts';

test('renderização oferece categorias e payload preserva cada seleção no contrato da API',()=>{
 const html=renderToStaticMarkup(<ContributionForm recordUrl="/aprendizagens/abc"/>);
 assert.match(html, /<select name="kind"/);
 for(const kind of ['error','source','relation']) {
  assert.ok(html.includes(`value="${kind}"`));
  const form=new FormData();
  form.set('kind',kind);
  form.set('description','Descrição da contribuição');
  form.set('record_url','/aprendizagens/abc');
  const {website,...payload}=contributionPayload(form);
  assert.equal(website,'');
  assert.equal(ContributionSchema.parse(payload).kind,kind);
 }
});
