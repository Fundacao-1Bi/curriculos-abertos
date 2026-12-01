import test from 'node:test';
import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { GlobalFooterContent, GlobalFooterFallback, GlobalHeaderContent, GlobalHeaderFallback } from '../src/components/global-navigation';

test('navegação pública preserva a edição em todos os destinos', () => {
  const publication = 'snapshot A&1';
  const header = renderToStaticMarkup(<GlobalHeaderContent name="Currículos" publication={publication} pathname="/comparar"/>);
  const footer = renderToStaticMarkup(<GlobalFooterContent name="Currículos" publication={publication}/>);

  for (const [html, paths] of [
    [header, ['/', '/buscar', '/comparar', '/fontes', '/desenvolvedores']],
    [footer, ['/', '/analises', '/publicacoes', '/downloads', '/contribuir']],
  ] as const) {
    for (const path of paths) assert.ok(html.includes(`href="${path}?publication=snapshot+A%261"`), path);
    assert.doesNotMatch(html, /href="\/admin\b/);
  }
  const currentLinks = header.match(/<a\b[^>]*aria-current="page"[^>]*>/g) ?? [];
  assert.equal(currentLinks.length, 1);
  assert.match(currentLinks[0], /href="\/comparar\?publication=snapshot\+A%261"/);
});

test('navegação global sem publicação mantém os caminhos normais', () => {
  const header = renderToStaticMarkup(<GlobalHeaderContent name="Currículos" publication={null}/>);
  assert.ok(header.includes('href="/buscar"'));
  assert.ok(!header.includes('publication='));
});

test('durante o carregamento, os atalhos mantêm o leitor na edição aberta', () => {
  const header = renderToStaticMarkup(<GlobalHeaderFallback name="Currículos"/>);
  const footer = renderToStaticMarkup(<GlobalFooterFallback/>);
  for (const html of [header, footer]) {
    assert.deepEqual([...html.matchAll(/href="([^"]+)"/g)].map(match => match[1]), ['#conteudo']);
  }
});
