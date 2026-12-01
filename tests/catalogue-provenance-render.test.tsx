import { test } from 'node:test';
import assert from 'node:assert/strict';
import { renderToStaticMarkup } from 'react-dom/server';
import { EvidenceList, LearningCard } from '../src/components/view';
import type { Source } from '../src/shared/contracts';

const sourceFixture:Source={
 id:'fonte',uf:'AL',title:'Referência',issuer:'Secretaria de Educação',document_type:'documento_curricular',
 official_url:'https://example.org/ato',artifact_url:null,stages:['EF'],components:[],normative_parts:[],
 redistribution:'Consulta pública',status:'extracted',
};

test('a state record distinguishes the national wording, inferred code and missing PDF page',()=>{
 const item={
  id:'ac-ef-000001',uf:'AC',code:'EF01GE02',text:'Enunciado nacional.',origem_texto:'bncc',
  code_origin:'inferred',paginas_pdf:[],kind:'habilidade',positions:[{stage:'EF'}],evidence:[],
 };
 const html=renderToStaticMarkup(<LearningCard item={item} publication="publicacao"/>);
 assert.match(html,/Redação da BNCC/);
 assert.match(html,/Código associado por inferência/);
 assert.match(html,/Página do PDF não identificada/);
 assert.doesNotMatch(html,/transcrição/i);
});

test('a technical catalogue location does not direct a reader to its repository as an original PDF',()=>{
 const source={...sourceFixture,id:'catalogo-pa-ef',title:'Catálogo do Pará',primary_document:false,
  document_type:'catalogo_de_extracao',official_url:'https://example.org/catalogo'};
 const evidence=[{source_id:source.id,page:null,section:'bnccs-pa-ef.json',excerpt:'Registro do catálogo'}];
 const html=renderToStaticMarkup(<EvidenceList evidence={evidence} sources={[source]} publication="publicacao"/>);
 assert.match(html,/O documento original ainda não foi identificado/);
 assert.match(html,/<details><summary>Referência no catálogo<\/summary>.*bnccs-pa-ef\.json.*<\/details>/s);
 assert.doesNotMatch(html,/href=/);
});

test('a known PDF page links to the artifact, while a catalogue reference keeps its original URL',()=>{
 const base={...sourceFixture,id:'al-computacao'};
 const evidence=[{source_id:base.id,page:12,excerpt:'Registro localizado'}];
 const render=(source:Source)=>renderToStaticMarkup(<EvidenceList evidence={evidence} sources={[source]} publication="publicacao"/>);
 assert.match(render(base),/href="https:\/\/example\.org\/ato"/);
 assert.match(render({...base,artifact_url:'https://example.org/documento.pdf'}),/href="https:\/\/example\.org\/documento\.pdf#page=12"/);
});
