import test from 'node:test';
import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { createElement } from 'react';
import { Empty } from '../src/components/view';

test('resultado vazio mantém a publicação histórica ao explorar aprendizagens',()=>{
 const html=renderToStaticMarkup(createElement(Empty,{publication:'snapshot A&1'}));
 assert.match(html,/href="\/buscar\?publication=snapshot\+A%261"/);
});

test('resultado vazio sem publicação usa o caminho normal',()=>{
 const html=renderToStaticMarkup(createElement(Empty));
 assert.match(html,/href="\/buscar"/);
});
