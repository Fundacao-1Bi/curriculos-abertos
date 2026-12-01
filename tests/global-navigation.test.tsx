import test from 'node:test';
import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { GlobalFooterContent, GlobalFooterFallback, GlobalHeaderContent, GlobalHeaderFallback } from '../src/components/global-navigation';

test('navegação global preserva a publicação histórica e codifica seu identificador',()=>{
 const publication='snapshot A&1';
 const header=renderToStaticMarkup(<GlobalHeaderContent name="Currículos" publication={publication}/>);
 const footer=renderToStaticMarkup(<GlobalFooterContent name="Currículos" publication={publication}/>);
 for(const path of ['/','/buscar','/comparar','/analises','/fontes','/desenvolvedores']) assert.ok(header.includes(`href="${path}?publication=snapshot+A%261"`),path);
 for(const path of ['/','/publicacoes','/downloads','/contribuir']) assert.ok(footer.includes(`href="${path}?publication=snapshot+A%261"`),path);
 assert.ok(footer.includes('href="/admin"'));
});

test('navegação global sem publicação mantém os caminhos normais',()=>{
 const header=renderToStaticMarkup(<GlobalHeaderContent name="Currículos" publication={null}/>);
 assert.ok(header.includes('href="/buscar"'));
 assert.ok(!header.includes('publication='));
});

test('fallback oferece navegação sem fingir que conhece a publicação histórica',()=>{
 const header=renderToStaticMarkup(<GlobalHeaderFallback name="Currículos"/>);
 const footer=renderToStaticMarkup(<GlobalFooterFallback/>);
 for(const html of [header,footer]) {
  assert.ok(html.includes('href="/publicacoes"'));
  assert.ok(html.includes('href="#conteudo"'));
  assert.ok(html.includes('Selecione a versão novamente no catálogo.'));
  assert.ok(!html.includes('href="/buscar"'));
 }
});
