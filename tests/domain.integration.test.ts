/** Synthetic fixtures in this file are isolated to a disposable *_test database. Never a published corpus. */
import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { migrate } from '../scripts/migrate';
import { pool } from '../src/db/client';
import { importBundle,setDefaultPublication,validateBundle } from '../src/domain/publication';
import { searchGroupedLearnings } from '../src/domain/grouped-search';
import { compareAligned } from '../src/domain/aligned-comparison';
import { stateVersions } from '../src/domain/state-versions';
import { cachedMatrixStateVersions, matrixDisciplines } from '../src/domain/matrix-versions-cache';
import { publishVisibility } from '../src/domain/visibility';
import { searchLearnings,getLearning,batchLearnings,listUfs,listCurricula,getStructure,listSources,getSource,listPublications,coverage,listRelations,panorama,compare,analyses,exportData } from '../src/domain/service';
import { csvCell } from '../src/domain/normalize';
import { testDatabaseName } from './domain-safety';
import type { Bundle,Learning,Source } from '../src/shared/contracts';
const allowed=process.env.DOMAIN_INTEGRATION_TEST==='1';
const source=(uf:'BR'|'SP'|'RJ'):Source=>({id:'test-source-'+uf,uf,title:'TEST FIXTURE '+uf,issuer:'Synthetic isolated test',official_url:'https://example.org/test',artifact_url:'https://example.org/test.pdf',stages:['EF'],components:['Matemática'],edition:'test-1',document_date:null,homologation_date:null,application_period:null,document_type:'test_fixture',normative_parts:['test'],redistribution:'Test only',collected_at:null,sha256:null,local_path:null,status:'test'});
const item=(id:string,uf:'BR'|'SP'|'RJ',code:string,years:number[]|null,text:string):Learning=>({id,curriculum_id:'test-source-'+uf,source_id:'test-source-'+uf,uf,code,text,normalized_text:'',editorial_note:null,kind:'habilidade',parent_id:null,positions:[{stage:'EF',component:'Matemática',area:null,years,year_label:years?'6º ao 9º':null,age_group:null,period:null}],evidence:[{source_id:'test-source-'+uf,page:1,printed_page:null,section:null,excerpt:text}],extraction_revision:'test'});
const bundle:Bundle={id:'test-publication-1',schema_version:'1.0.0',created_at:'2026-10-28T00:00:00Z',extraction_revision:'test-1',mapping_revision:'test-1',sources:[source('BR'),source('SP'),source('RJ')],items:[item('br-a','BR','EF69MA01',[6,7,8,9],'Relações de proporção e números.'),item('sp-a','SP','EF69MA01-A',[6,7,8,9],'Relações de proporção na alimentação.'),item('sp-b','SP','SP69MA01*',[6,7,8,9],'Analisar frações e operações.'),item('rj-a','RJ','EF69MA01',null,'Estudar relações e proporções.')],relations:[{id:'r1',members:[{item_id:'sp-a',role:'source',scope:'part'},{item_id:'sp-b',role:'source',scope:'part'},{item_id:'br-a',role:'target',scope:'reference'}],relation_type:'desdobramento',origin:'source_declaration',technical_validation_status:'verified',pedagogical_review_status:'not_reviewed',publication_status:'published',method:'TEST',evidence:[]},{id:'r2',members:[{item_id:'rj-a',role:'source',scope:'part'},{item_id:'br-a',role:'target',scope:'reference'}],relation_type:'referencia_nacional',origin:'source_declaration',technical_validation_status:'verified',pedagogical_review_status:'not_reviewed',publication_status:'published',method:'TEST',evidence:[]}],coverage:[{uf:'SP',stage:'EF',ready:false,reconciled:false,expected_parts:2,processed_parts:1}],changelog:[]};
before(async()=>{if(!allowed)return;const name=testDatabaseName(process.env.DATABASE_URL);const current=await pool.query('SELECT current_database() AS name');if(current.rows[0]?.name!==name)throw Error('Connected database differs from owned test target.');await pool.query('DROP SCHEMA public CASCADE');await pool.query('CREATE SCHEMA public');await migrate();await importBundle(bundle,{makeDefault:true});});
after(async()=>{await pool.end();});
test('search cards group before pagination and keep state-specific codes and the full publication coverage', {skip:!allowed}, async () => {
 const search = {publication:bundle.id, component:'Matemática', limit:1};
 const first = await searchGroupedLearnings(search);
 assert.equal(first.recordsTotal, 4);
 assert.equal(first.total, 3);
 assert.equal(first.data[0].item.id, 'br-a');
 const status = 'correspondencia_documentada';
 const states = [
   {uf:'RJ', base:[{id:'rj-a', code:'EF69MA01', status}], variants:[], related:[]},
   {uf:'SP', base:[], variants:[{id:'sp-a', code:'EF69MA01-A', status},{id:'sp-b', code:'SP69MA01*', status}], related:[]},
 ];
 assert.deepEqual(first.data[0].linkedUfs, states);
 const second = await searchGroupedLearnings({...search, page:2});
 assert.equal(second.data[0].item.id, 'sp-a');
 assert.equal(second.data[0].linkedUfs, null);
 // A local wording can select the national card while the UF comparison still covers the entire edition.
 const byWording = await searchGroupedLearnings({...search, q:'Estudar relações e proporções'});
 assert.equal(byWording.recordsTotal, 1);
 assert.equal(byWording.data[0].item.id, 'br-a');
 assert.deepEqual(byWording.data[0].linkedUfs, states);
 const beyond = await searchGroupedLearnings({...search, page:4});
 assert.deepEqual(beyond.data, []);
 assert.equal(beyond.total, 3);
});
test('bundle validation rejects duplicate IDs, dangling sources and missing localizers',()=>{validateBundle(bundle);assert.throws(()=>validateBundle({...bundle,items:[...bundle.items,bundle.items[0]]}),/duplicado/);assert.throws(()=>validateBundle({...bundle,items:[{...bundle.items[0],uf:'SP'}]}),/UF divergente/);assert.throws(()=>validateBundle({...bundle,items:[{...bundle.items[0],positions:[{...bundle.items[0].positions[0],stage:'EM'}]}]}),/Etapa divergente/);assert.throws(()=>validateBundle({...bundle,items:[{...bundle.items[0],pedagogical_review_status:'human_reviewed'}]}),/sem evento humano/);assert.throws(()=>validateBundle({...bundle,items:[{...bundle.items[0],source_id:'missing'}]}),/não encontrada/);assert.throws(()=>validateBundle({...bundle,items:[{...bundle.items[0],evidence:[{source_id:'test-source-BR',page:null,printed_page:null,section:null,excerpt:'test'}]}]}),/Localizador/);});
test('panorama can display the separate wording of every state adaptation', {skip:!allowed}, async () => {
 const result=await stateVersions(bundle.id,['br-a'],{includeText:true});
 const sp=result.get('br-a')?.find(state=>state.uf==='SP');
 assert.deepEqual(sp?.variants.map(({id,text})=>[id,text]),bundle.items.slice(1,3).map(({id,text})=>[id,text]));
});
test('matrix cache uses the same edition and classification as individual state lookups', {skip:!allowed}, async () => {
 const extra=[
  item('sp-prefix','SP','SP–EF69MA01-B',[8],'Variante estadual sem vínculo explícito.'),
  item('rj-wrong-prefix','RJ','SP-EF69MA01-C',[8],'Prefixo de outra UF.'),
  item('rj-number','RJ','EF69MA010',[8],'Código numérico mais longo.'),
  item('rj-spacing','RJ','ef69ma\u00a001',[8],'Código-base com espaço.'),
  item('br-duplicate-1','BR','EF69MA02',[8],'Referência nacional com código repetido.'),
  item('br-duplicate-2','BR','EF69MA02',[8],'Outra referência com o mesmo código.'),
  item('sp-duplicate','SP','EF69MA02',[8],'Somente a primeira referência tem vínculo explícito.'),
 ];
 const duplicateLink={...bundle.relations[1],id:'r-duplicate',members:[
  {...bundle.relations[1].members[0],item_id:'sp-duplicate'},
  {...bundle.relations[1].members[1],item_id:'br-duplicate-1'},
 ]};
 const edition={...bundle,id:'test-matrix-edition-cache',items:[...bundle.items,...extra],relations:[...bundle.relations,duplicateLink]};
 await importBundle(edition,{makeDefault:false});
 const ids=['br-a','br-duplicate-1','br-duplicate-2'];
 const indexed=await cachedMatrixStateVersions(edition.id,ids);
 assert.deepEqual(indexed,await stateVersions(edition.id,ids));
 assert.ok(indexed.get('br-a')?.some(state=>state.variants.some(record=>record.id==='sp-prefix')));
 assert.deepEqual(indexed.get('br-duplicate-2'),[]);
 assert.equal((await cachedMatrixStateVersions(edition.id,['br-a'])).get('br-a'),indexed.get('br-a'));
 assert.notDeepEqual((await cachedMatrixStateVersions(bundle.id,['br-a'])).get('br-a'),indexed.get('br-a'));
 assert.deepEqual(await matrixDisciplines(edition.id,'EF'),{components:['Matemática'],areas:[]});
});
test('comparison query groups state versions before pagination and retains related wording', {skip:!allowed}, async () => {
 const scope = {publication:bundle.id, stage:'EF', component:'componente:matematica', q:'frações'};
 const first = await compareAligned({...scope, ufs:['SP','RJ'], limit:1});
 assert.equal(first.summary.total, 1);
 assert.equal(first.rows[0].national.code, 'EF69MA01');
 assert.deepEqual(first.rows[0].cells.map(cell => cell.occurrences.map(occurrence => occurrence.item.id)), [['sp-a','sp-b'],['rj-a']]);
 assert.equal(first.rows[0].cells[0].occurrences[0].source?.id, 'test-source-SP');
 const next = await compareAligned({...scope, ufs:['RJ','SP'], limit:1, page:2});
 assert.deepEqual(next.summary, first.summary);
 assert.deepEqual(next.rows, []);
 const narrow = await compareAligned({...scope, ufs:['SP','RJ'], year:'7'});
 assert.equal(narrow.rows[0].cells[1].status, 'dados_insuficientes');
});
test('CSV neutralizes executable formulas and quotes without altering canonical JSON',()=>{assert.equal(csvCell('=SUM(1,2)'),`"'=SUM(1,2)"`);assert.equal(csvCell('a"b'),`"a""b"`);assert.equal(bundle.items[0].text,'Relações de proporção e números.');});
test('real PostgreSQL contracts and filters',{skip:!allowed},async()=>{
 const exact=await searchLearnings({q:'EF69MA01',limit:1});assert.equal(exact.data[0].code,'EF69MA01');assert.equal(exact.total,3);assert.match(String(exact.next),/publication=test-publication-1/);
 const accent=await searchLearnings({q:'proporcao'});assert.equal(accent.total,2);
 const year=await searchLearnings({year:'7',uf:'SP'});assert.equal(year.total,2);assert.deepEqual(year.data[0].positions[0].years,[6,7,8,9]);
 assert.equal((await searchLearnings({year:'7',uf:'RJ'})).total,0);assert.equal((await searchLearnings({year:'7',uf:'RJ',include_unknown_positions:true})).total,1);
 const suffix=await searchLearnings({q:'SP69MA01*'});assert.equal(suffix.data[0].code,'SP69MA01*');
 assert.equal((await getLearning('sp-a')).data.text,bundle.items[1].text);
 const batch=await batchLearnings(['sp-a','missing',3]);assert.deepEqual(batch.data.map(x=>x.status),['found','not_found','invalid']);
 await assert.rejects(()=>searchLearnings({limit:101}),/limite/);await assert.rejects(()=>getLearning('missing'),/inexistente/);
 const ufs=await listUfs();assert.equal(ufs.data.length,27);assert.equal(ufs.data.find(x=>x.uf==='SP')?.ready,false);assert.equal(ufs.data.find(x=>x.uf==='SP')?.source_count,1);
 assert.equal((await listCurricula()).data.length,3);assert.equal((await getStructure('test-source-SP')).data[0].item_count,2);
 assert.equal((await listSources()).total,3);assert.equal((await getSource('test-source-SP')).data.uf,'SP');assert.equal((await coverage()).total,1);
 assert.equal((await listRelations({item_id:'br-a'})).total,2);
 const pano=await panorama('br-a');assert.equal(pano.data.ufs.length,27);assert.equal(pano.data.ufs.find(x=>x.uf==='SP')?.total,2);assert.equal(pano.data.ufs.find(x=>x.uf==='AC')?.status,'dados_insuficientes');
 const cmp=await compare({ufs:['SP','RJ']});assert.equal(cmp.data.comparable,true);assert.equal(cmp.data.shared_references.length,1);await assert.rejects(()=>compare({ufs:['SP','SP']}),/distintas/);
 const stats=await analyses();assert.equal(stats.data.unique_items,4);assert.equal(stats.data.relations,2);assert.equal(stats.data.position_occurrences,4);
 const exp=await exportData();const exported=JSON.parse(exp.data.content);assert.equal((await importBundle(exported)).already_imported,true);assert.equal(exported.items.length,4);assert.equal(exported.relations.length,2);assert.equal(exported.sources.length,3);
 const cut=JSON.parse((await exportData({uf:'SP'})).data.content);assert.equal(cut.export_manifest.matched_item_count,2);assert.equal(cut.items.length,3);assert.equal(cut.relations.length,1);assert.deepEqual(cut.export_manifest.support_item_ids,['br-a']);validateBundle(cut);assert.notEqual(cut.id,bundle.id);assert.equal(cut.parent_publication,bundle.id);assert.equal((await importBundle(cut,{makeDefault:false})).item_count,3);
 const csv=await exportData({},'csv');assert.match(csv.data.content,/record_type,id,payload_json/);assert.match(csv.data.content,/source/);assert.match(csv.data.content,/positions/);
 assert.equal(stats.data.matrix.rows.length,1);assert.equal(stats.data.matrix.rows[0].ufs.length,27);assert.equal(stats.data.matrix.rows[0].ufs.find(x=>x.uf==='SP')?.item_count,2);
 const report=JSON.parse((await exportData({view:'comparison',ufs:'SP,RJ',limit:1})).data.content);assert.equal(report.data.columns[0].items.length,2);assert.equal(report.export_manifest.unpaginated,true);
 const panoExport=JSON.parse((await exportData({view:'panorama',item_id:'br-a',limit:1})).data.content);assert.equal(panoExport.data.ufs.find((x:{uf:string})=>x.uf==='SP').items.length,2);
 assert.equal((await searchLearnings({national_id:'br-a',uf:'SP'})).total,2);assert.equal((await listSources({q:'fixture'})).total,3);
});
test('immutable import, snapshot pinning and auditable rollback',{skip:!allowed},async()=>{
 assert.equal((await importBundle(bundle,{makeDefault:true})).already_imported,true);
 await assert.rejects(()=>importBundle({...bundle,created_at:'2026-10-28T01:00:00Z'}),/já existe/);
 await assert.rejects(()=>pool.query("UPDATE items SET text='corrupted' WHERE id='sp-a'"),/immutable/);
 const next={...bundle,id:'test-publication-2',created_at:'2026-10-28T02:00:00Z',items:bundle.items.map(i=>i.id==='sp-a'?{...i,text:'Revisão de transcrição.'}:i)};
 await importBundle(next,{makeDefault:true});assert.equal((await getLearning('sp-a')).data.text,'Revisão de transcrição.');assert.equal((await getLearning('sp-a',{publication:'test-publication-1'})).data.text,bundle.items[1].text);
 await setDefaultPublication('test-publication-1',{id:'test-runner',actor_type:'automated',reason:'Controlled rollback test'});assert.equal((await getLearning('sp-a')).publication,'test-publication-1');assert.equal((await listPublications()).total,2);assert.ok(!(await listPublications()).data.some(x=>x.id.includes('-slice-')));
 const events=await pool.query("SELECT actor_type FROM publication_events WHERE actor_id='test-runner'");assert.equal(events.rows[0].actor_type,'automated');
 await migrate();
});

test('concurrent identical revision prepares take their repeatable-read snapshots after the writer lock',{skip:!allowed},async()=>{
 const {prepareRelationalRevision}=await import('../src/domain/revisions');
 const meta={id:'test-relational-revision-concurrent',created_at:'2026-10-28T04:30:00Z',extraction_revision:'test-curation',mapping_revision:'test-curation'};
 const changes=[{entity:'item' as const,record_id:'sp-a',text:'Transcrição concorrente idempotente.',reason:'Regressão de concorrência no banco isolado.',actor_id:'automated-test-runner',actor_type:'automated' as const,at:'2026-10-28T04:30:00Z'}];
 const blocker=await pool.connect();let blockerTransaction=false;let concurrent:Promise<Awaited<ReturnType<typeof prepareRelationalRevision>>[]>|undefined;let waiting=0;
 try{
  await blocker.query('BEGIN');blockerTransaction=true;await blocker.query('SELECT pg_advisory_xact_lock(81726354)');
  concurrent=Promise.all([prepareRelationalRevision(bundle.id,changes,meta),prepareRelationalRevision(bundle.id,changes,meta)]);
  const deadline=Date.now()+10_000;
  while(Date.now()<deadline){
   waiting=(await pool.query("SELECT count(*)::int AS n FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() AND wait_event_type='Lock' AND (query LIKE '%pg_advisory_lock(81726354)%' OR query LIKE '%pg_advisory_xact_lock(81726354)%')")).rows[0].n;
   if(waiting>=2)break;
   await new Promise(resolve=>setTimeout(resolve,25));
  }
 }finally{
  if(blockerTransaction){try{await blocker.query('ROLLBACK');}catch{}}
  blocker.release();
 }
 assert.ok(concurrent);
 const results=await concurrent;
 assert.equal(waiting,2,'Both prepares must be queued behind the test-owned writer lock before it is released.');
 assert.deepEqual(results.map(result=>result.already_imported).sort(),[false,true]);
 assert.equal(results[0].sha256,results[1].sha256);
});

test('positionless items remain unknown and enter year filters only through explicit option and documented source context',{skip:!allowed},async()=>{
 const unknown={...item('sp-positionless','SP','UNCLASSIFIED',null,'Seção com posicionamento não identificado.'),code:null,positions:[],kind:'secao_normativa',position_unknown_reason:'Posicionamento não identificado na extração.'};
 const edition={...bundle,id:'test-unpositioned-publication',items:[...bundle.items,unknown]};await importBundle(edition,{makeDefault:true});
 const base={publication:edition.id,uf:'SP',year:'7'};
 assert.equal((await searchLearnings(base)).total,2);
 const included=await searchLearnings({...base,include_unknown_positions:true});assert.equal(included.total,3);assert.deepEqual(included.data.find(x=>x.id===unknown.id)?.positions,[]);
 assert.equal((await searchLearnings({...base,stage:'EF',include_unknown_positions:true})).total,3);
 assert.equal((await searchLearnings({...base,stage:'EM',include_unknown_positions:true})).total,0);
 assert.equal((await searchLearnings({...base,component:'Matemática',include_unknown_positions:true})).total,3);
 assert.equal((await searchLearnings({...base,area:'Linguagens',include_unknown_positions:true})).total,0);
});

test('destructive integration guard validates the database path rather than credentials/host substrings',()=>{assert.equal(testDatabaseName('postgresql://u:p@localhost/curriculum_test_012345abcdef'),'curriculum_test_012345abcdef');for(const url of ['postgresql://curriculum_test:p@localhost/production','postgresql://u:curriculum_test@localhost/production','postgresql://u:p@curriculum_test.example/production','postgresql://u:p@localhost/production?database=curriculum_test','postgresql://u:p@localhost/curriculum_test_other_team'])assert.throws(()=>testDatabaseName(url),/Refusing/);});

test('real sharded import verifies every part before atomic promotion and streams self-contained snapshots',{skip:!allowed},async()=>{
 const {mkdir,mkdtemp,writeFile,readFile,rm}=await import('node:fs/promises');const {resolve,relative}=await import('node:path');const {gzipSync}=await import('node:zlib');const {createHash}=await import('node:crypto');
 const {importShardedManifest,verifyShardedManifest,importArtifactFile}=await import('../src/domain/shards');const {streamExportToFile}=await import('../src/domain/stream-exports');
 await mkdir('var',{recursive:true});const root=await mkdtemp(resolve('var','domain-shard-test-'));const digest=(b:Buffer|string)=>createHash('sha256').update(b).digest('hex');
 try{
  const {items:fixtureItems,relations:fixtureRelations,...metadata}=bundle;
  const part=async(kind:'items'|'relations',values:unknown[],label:string)=>{const decoded=Buffer.from(values.map(v=>JSON.stringify(v)).join('\n')+'\n');const raw=gzipSync(decoded);const path=resolve(root,label+'.jsonl.gz');await writeFile(path,raw);return{kind,path:relative(process.cwd(),path),sha256:digest(raw),bytes:raw.length,decoded_sha256:digest(decoded),decoded_bytes:decoded.length,records:values.length};};
  const manifest={...metadata,id:'test-sharded-publication',format:'curriculos-abertos/sharded-v1' as const,item_count:fixtureItems.length,relation_count:fixtureRelations.length,parts:[await part('items',fixtureItems,'items'),await part('relations',fixtureRelations,'relations')]};
  assert.deepEqual(await verifyShardedManifest(manifest,root),{item_count:4,relation_count:2,source_count:3});
  const hash=digest(JSON.stringify(manifest));assert.equal((await importShardedManifest(manifest,hash,{root,makeDefault:false})).already_imported,false);assert.equal((await importShardedManifest(manifest,hash,{root})).already_imported,true);
  await assert.rejects(()=>getLearning('sp-a',{publication:manifest.id}),e=>e instanceof Error&&'status'in e&&e.status===404);await assert.rejects(()=>batchLearnings(['sp-a'],{publication:manifest.id}),e=>e instanceof Error&&'status'in e&&e.status===404);await assert.rejects(()=>exportData({publication:manifest.id}),e=>e instanceof Error&&'status'in e&&e.status===404);assert.ok(!(await listPublications()).data.some(x=>x.id===manifest.id));
  const internal=await import('../src/domain/service');assert.equal((await internal.getLearningInternal('sp-a',manifest.id)).data.text,bundle.items[1].text);assert.equal((await internal.searchLearningsInternal({publication:manifest.id,uf:'SP'})).total,2);assert.equal((await internal.getPublicationInternal(manifest.id)).data.visibility_status,'prepared');assert.equal((await internal.listSourcesInternal({publication:manifest.id})).total,3);await setDefaultPublication(manifest.id,{id:'authorized-test-publisher',actor_type:'automated',reason:'Explicit publication of an isolated test snapshot.'});
  const stored=await pool.query("SELECT storage_format,payload ? 'items' AS embedded_items,item_count FROM publications WHERE id=$1",[manifest.id]);assert.equal(stored.rows[0].storage_format,'relational-v1');assert.equal(stored.rows[0].embedded_items,false);assert.equal(stored.rows[0].item_count,4);
  assert.equal((await getLearning('sp-a',{publication:manifest.id})).data.text,bundle.items[1].text);
  const exported=await streamExportToFile({publication:manifest.id},'json',resolve(root,'snapshot.json'));const bytes=await readFile(resolve(root,'snapshot.json'));assert.equal(exported.sha256,digest(bytes));assert.equal(exported.size,bytes.length);const decoded=JSON.parse(bytes.toString());validateBundle(decoded);assert.equal(decoded.items.length,4);assert.equal(decoded.relations.length,2);assert.equal((await importBundle(decoded)).already_imported,true);await writeFile(resolve(root,'snapshot.json.sha256'),digest(bytes));const converted=await importArtifactFile(resolve(root,'snapshot.json'),{root,makeDefault:false,streamSnapshot:true,cacheRoot:resolve(root,'cache')});assert.equal(converted.already_imported,true);assert.equal(converted.id,manifest.id);
  const csv=await streamExportToFile({publication:manifest.id,uf:'SP'},'csv',resolve(root,'snapshot.csv'));assert.equal(csv.record_count,2);assert.match(await readFile(resolve(root,'snapshot.csv'),'utf8'),/record_type,id,payload_json/);
  const slicePath=resolve(root,'slice.json');await streamExportToFile({publication:manifest.id,uf:'SP'},'json',slicePath);const slice=JSON.parse(await readFile(slicePath,'utf8'));assert.equal(slice.source_count,slice.sources.length);assert.equal(slice.source_count,2);assert.equal(slice.item_count,slice.items.length);assert.equal(slice.relation_count,slice.relations.length);await writeFile(slicePath+'.sha256',digest(await readFile(slicePath)));const sliceConversion=await importArtifactFile(slicePath,{root,makeDefault:false,streamSnapshot:true,cacheRoot:resolve(root,'slice-cache')});assert.ok('source_count' in sliceConversion);assert.equal(sliceConversion.source_count,2);
  const broken={...manifest,id:'test-sharded-invalid',parts:[manifest.parts[0],await part('relations',[{...fixtureRelations[0],members:[{item_id:'absent',role:'source',scope:'test'},{item_id:'br-a',role:'target',scope:'test'}]},fixtureRelations[1]],'broken')]};
  await assert.rejects(()=>importShardedManifest(broken,digest(JSON.stringify(broken)),{root,makeDefault:true}),/Membro inválido/);assert.equal((await pool.query('SELECT count(*)::int count FROM publications WHERE id=$1',[broken.id])).rows[0].count,0);
  await writeFile(resolve(root,'items.jsonl.gz'),'tampered');await assert.rejects(()=>importShardedManifest(manifest,hash,{root}),/Tamanho|Checksum/);
 }finally{await rm(root,{recursive:true,force:true});}
});

test('curation clones relational snapshots without embedding collections or turning publication approval into pedagogy',{skip:!allowed},async()=>{
 const {validateRelationalRevision,prepareRelationalRevision}=await import('../src/domain/revisions');
 const meta={id:'test-relational-revision',created_at:'2026-10-28T05:00:00Z',extraction_revision:'test-curation',mapping_revision:'test-curation'};
 const changes=[{entity:'item' as const,record_id:'sp-a',text:'Transcrição corrigida para teste isolado.',reason:'Conferência técnica no teste isolado.',actor_id:'automated-test-runner',actor_type:'automated' as const,at:'2026-10-28T05:00:00Z'},{entity:'relation' as const,record_id:'r1',decision:'accept' as const,review_type:'publication' as const,reason:'Decisão de publicação automatizada de teste.',actor_id:'automated-test-runner',actor_type:'automated' as const,at:'2026-10-28T05:00:00Z'}];
 const validation=await validateRelationalRevision(bundle.id,changes,meta);const result=await prepareRelationalRevision(bundle.id,changes,meta,{sha256:validation.sha256});assert.equal(result.item_count,4);await assert.rejects(()=>getLearning('sp-a',{publication:meta.id}),e=>e instanceof Error&&'status'in e&&e.status===404);await setDefaultPublication(meta.id,{id:'authorized-test-publisher',actor_type:'automated',reason:'Explicitly publish curated isolated fixture.'});assert.equal((await getLearning('sp-a',{publication:meta.id})).data.text,changes[0].text);assert.equal((await getLearning('sp-a',{publication:bundle.id})).data.text,bundle.items[1].text);
 const relation=(await listRelations({publication:meta.id,item_id:'sp-a'})).data[0];assert.equal(relation.origin,'source_declaration');assert.equal(relation.pedagogical_review_status,'not_reviewed');assert.equal(relation.publication_status,'published');
 const record=(await pool.query("SELECT storage_format,payload ? 'items' AS embedded FROM publications WHERE id=$1",[meta.id])).rows[0];assert.equal(record.storage_format,'relational-v1');assert.equal(record.embedded,false);
 const exported=JSON.parse((await exportData({publication:meta.id})).data.content);assert.equal((await importBundle(exported)).already_imported,true);
});


test('documented code aliases preserve canonical glyphs and hierarchy supports direct child navigation',{skip:!allowed},async()=>{
 const node={...item('sp-node','SP','TECHNICAL-NODE',[6,7,8,9],'Unidade temática documentada.'),code:null,kind:'unidade_tematica',source_number:2,source_order:40,document_order:3};
 const spaced={...item('sp-spaced','SP','MS.EI01EO00. n. 07',[1],'Código local com espaçamento documentado.'),code_search_form:'MS.EI01EO00.n.07'};
 const aliased={...item('sp-alias','SP','EF05CO011',[5],'Código com grafia original preservada.'),code_aliases:['EF05CO11']};
 const edition={...bundle,id:'test-hierarchy-and-aliases',items:[...bundle.items.map(i=>i.id==='sp-a'?{...i,parent_id:node.id}:i),node,aliased,spaced]};await importBundle(edition,{makeDefault:true});
 const found=await searchLearnings({publication:edition.id,q:'ef05co11'});assert.equal(found.total,1);assert.equal(found.data[0].code,'EF05CO011');assert.deepEqual(found.data[0].code_aliases,['EF05CO11']);
 const compact=await searchLearnings({publication:edition.id,q:'MS.EI01EO00.n.07'});assert.equal(compact.total,1);assert.equal(compact.data[0].code,'MS.EI01EO00. n. 07');
 const children=await searchLearnings({publication:edition.id,parent_id:node.id});assert.equal(children.total,1);assert.equal(children.data[0].id,'sp-a');
 const structure=await getStructure('test-source-SP',{publication:edition.id});const hierarchy=structure.hierarchy as {nodes:{id:string;child_count:number;learning_child_count:number;source_number:number;source_order:number;document_order:number}[]};assert.equal(hierarchy.nodes.find(n=>n.id===node.id)?.child_count,1);assert.equal(hierarchy.nodes.find(n=>n.id===node.id)?.learning_child_count,1);assert.equal(hierarchy.nodes.find(n=>n.id===node.id)?.source_number,2);assert.equal(hierarchy.nodes.find(n=>n.id===node.id)?.source_order,40);assert.equal(hierarchy.nodes.find(n=>n.id===node.id)?.document_order,3);
 const cyclic={...bundle,items:bundle.items.map(i=>i.id==='sp-a'?{...i,parent_id:'sp-b'}:i.id==='sp-b'?{...i,parent_id:'sp-a'}:i)};assert.throws(()=>validateBundle(cyclic),/cíclica/);
});


test('prepared visibility cannot be bypassed by IDs or direct default-pointer writes',{skip:!allowed},async()=>{
 const edition={...bundle,id:'test-prepared-private'};await importBundle(edition,{makeDefault:false});
 await assert.rejects(()=>pool.query('UPDATE current_publication SET publication_id=$1 WHERE singleton=true',[edition.id]),/explicitly published/);
 for(const operation of [()=>listPublications({publication:edition.id}),()=>searchLearnings({publication:edition.id}),()=>panorama('br-a',{publication:edition.id}),()=>compare({publication:edition.id,ufs:['SP','RJ']}),()=>listSources({publication:edition.id}),()=>coverage({publication:edition.id})])await assert.rejects(operation,e=>e instanceof Error&&'status'in e&&e.status===404);
 await setDefaultPublication(edition.id,{id:'test-authorized-administrator',actor_type:'automated',reason:'Authorization test publishes a complete isolated snapshot.'});assert.equal((await searchLearnings({publication:edition.id})).total,4);
 await setDefaultPublication(bundle.id,{id:'test-authorized-administrator',actor_type:'automated',reason:'Rollback preserves previously published snapshot visibility.'});assert.equal((await getLearning('sp-a',{publication:edition.id})).data.id,'sp-a');
 await assert.rejects(()=>pool.query("UPDATE publication_visibility SET status='prepared',published_at=NULL WHERE publication_id=$1",[edition.id]),/cannot be erased/);
});


test('national matrix excludes structural/legal records but includes explicitly classified uncoded competencies',{skip:!allowed},async()=>{
 const object={...item('br-object','BR','CONTEXT',null,'Objeto de conhecimento usado apenas como contexto.'),code:null,kind:'objeto_conhecimento'};
 const act={...item('br-act','BR','NORM',null,'Artigo normativo usado apenas como contexto.'),code:null,kind:'artigo_normativo'};
 const competency={...item('br-competency','BR','COMP',null,'Competência geral de aprendizagem explicitamente classificada.'),code:null,kind:'competencia_geral'};
 const edition={...bundle,id:'test-national-learning-matrix',items:[...bundle.items,object,act,competency]};await importBundle(edition,{makeDefault:true});
 const report=await analyses({publication:edition.id});assert.equal(report.data.unique_items,7);assert.equal(report.data.learning_items,5);assert.equal(report.data.structural_or_documentary_items,2);assert.equal(report.data.matrix.total,2);assert.deepEqual(new Set(report.data.matrix.rows.map(r=>r.national_item.id)),new Set(['br-a','br-competency']));assert.ok(report.data.matrix.learning_kinds_included.includes('competencia_geral'));const first=await analyses({publication:edition.id,limit:1});assert.match(String(first.data.matrix.next),/^\/api\/v1\/analises\?/);const second=await analyses({publication:edition.id,limit:1,page:2});assert.notEqual(first.data.matrix.rows[0].national_item.id,second.data.matrix.rows[0].national_item.id);
 const structural=await analyses({publication:edition.id,kind:'objeto_conhecimento'});assert.equal(structural.data.unique_items,1);assert.equal(structural.data.matrix.total,0);assert.match(structural.data.matrix.no_rows_reason??'',/estrutural ou documental/);
 assert.equal((await searchLearnings({publication:edition.id,record_scope:'learning'})).total,5);
 const documentary={publication:edition.id,record_scope:'documentary'} as const;
 assert.deepEqual(new Set((await searchLearnings(documentary)).data.map(row=>row.id)),new Set([object.id,act.id]));
 assert.equal((await analyses(documentary)).data.unique_items,2);
 assert.equal(JSON.parse((await exportData(documentary)).data.content).export_manifest.matched_item_count,2);
});

test('SQL matrix and local cohorts include literal uncoded competencies/capacities while retaining non-learning documentary roles',{skip:!allowed},async()=>{
 const roleItem=(id:string,uf:'BR'|'SP',kind:string):Learning=>({...item(id,uf,'unused',null,'TEST FIXTURE — papel documental '+kind),code:null,kind});
 const national=[roleItem('br-common-ifa','BR','competencia_comum_ifa'),roleItem('br-general-computing','BR','competencia_geral_computacao'),roleItem('br-capacity-block','BR','conjunto_capacidades_demonstradas')];
 const parent=roleItem('local-unit','SP','unidade_curricular');
 const local=[roleItem('local-capacity','SP','capacidade'),roleItem('local-specific','SP','aprendizagem_especifica'),roleItem('local-skill-no-code','SP','habilidade_componente_sem_codigo'),roleItem('local-professional','SP','competencia_profissional'),roleItem('local-normal-course','SP','competencia_geral_docente'),roleItem('local-course-expectation','SP','objetivo_curso_especifico')].map(row=>({...row,parent_id:parent.id}));
 const excluded=[roleItem('br-experience','BR','experiencia_aprendizagem'),roleItem('br-system-objective','BR','objetivo_normativo'),roleItem('br-right','BR','direito_aprendizagem'),roleItem('br-mention','BR','referencia_no_documento'),roleItem('br-context-object','BR','objeto_conhecimento'),roleItem('br-legal-act','BR','artigo_normativo'),roleItem('br-formative-purpose','BR','objetivo_formativo'),roleItem('local-right','SP','direito_aprendizagem'),roleItem('local-assessment','SP','criterio_avaliacao'),roleItem('local-course-purpose','SP','objetivo_curso_geral'),roleItem('local-trail-purpose','SP','objetivo_trilha'),roleItem('local-ementa','SP','ementa'),roleItem('local-unknown','SP','tipo_novo_sem_classificacao')].map(row=>row.uf==='SP'?{...row,parent_id:parent.id}:row);
 const edition={...bundle,id:'test-explicit-kind-roles',items:[...bundle.items,...national,...local,...excluded,parent],relations:[...bundle.relations,{...bundle.relations[0],id:'new-literal-link',members:[{item_id:'local-capacity',role:'source' as const,scope:'Explicit synthetic test relation'},{item_id:'br-common-ifa',role:'target' as const,scope:'Reference only; no equivalence asserted'}]}]};await importBundle(edition,{makeDefault:true});
 const report=await analyses({publication:edition.id});assert.equal(report.data.unique_items,27);assert.equal(report.data.learning_items,13);assert.equal(report.data.structural_or_documentary_items,14);assert.equal(report.data.formative_purpose_items,3);assert.equal(report.data.rights_items,2);assert.equal(report.data.assessment_items,1);assert.equal(report.data.contextual_items,4);assert.equal(report.data.normative_items,2);assert.equal(report.data.experience_items,1);assert.equal(report.data.unclassified_items,1);assert.equal(Object.values(report.data.kind_categories).reduce((sum,count)=>sum+count,0),27);
 assert.equal(report.data.matrix.total,4);assert.deepEqual(new Set(report.data.matrix.rows.map(row=>row.national_item.id)),new Set(['br-a',...national.map(row=>row.id)]));
 for(const kind of ['competencia_comum_ifa','competencia_geral_computacao']){const filtered=await analyses({publication:edition.id,uf:'BR',kind});assert.equal(filtered.data.learning_items,1);assert.equal(filtered.data.matrix.total,1);assert.equal(filtered.data.matrix.rows[0].national_item.kind,kind);assert.equal(filtered.data.matrix.rows[0].national_item.code,null);assert.equal(filtered.data.matrix.no_rows_reason,null);}
 for(const kind of ['experiencia_aprendizagem','objetivo_normativo','direito_aprendizagem','referencia_no_documento','artigo_normativo','objetivo_formativo']){const filtered=await analyses({publication:edition.id,uf:'BR',kind});assert.equal(filtered.data.unique_items,1);assert.equal(filtered.data.learning_items,0);assert.equal(filtered.data.matrix.total,0);assert.ok(filtered.data.matrix.no_rows_reason);assert.equal((await searchLearnings({publication:edition.id,uf:'BR',kind})).total,1);}
 const cohort=await analyses({publication:edition.id,uf:'SP',curriculum:'test-source-SP'});assert.equal(cohort.data.matrix.scope.local_learning_items,8);assert.equal(cohort.data.matrix.scope.local_items_consulted,15);assert.equal(cohort.data.matrix.scope.projected_national_references,2);
 const hierarchy=(await getStructure('test-source-SP',{publication:edition.id})).hierarchy as {nodes:{id:string;child_count:number;learning_child_count:number}[]};const unit=hierarchy.nodes.find(node=>node.id===parent.id)!;assert.equal(unit.child_count,12);assert.equal(unit.learning_child_count,6);assert.match(report.data.methodology,/granularidades|granularidade/);assert.match(report.data.learning_kind_policy.legacy_complement,/direitos/);
});


test('local curriculum filters project unique national references while preserving unmatched local items and other UF contexts',{skip:!allowed},async()=>{
 const unmatched=item('sp-unmapped','SP','SP-LOCAL-ONLY',[6,7,8,9],'Aprendizagem local legítima sem vínculo identificado.');
 const edition={...bundle,id:'test-local-matrix-projection',items:[...bundle.items,unmatched]};await importBundle(edition,{makeDefault:true});
 const report=await analyses({publication:edition.id,uf:'SP',curriculum:'test-source-SP'});const matrix=report.data.matrix;assert.equal(matrix.total,1);assert.equal(matrix.rows[0].national_item.id,'br-a');assert.equal(matrix.scope.mode,'local_reference_projection');assert.equal(matrix.scope.local_items_consulted,3);assert.equal(matrix.scope.local_items_with_identified_link,2);assert.equal(matrix.scope.local_items_without_identified_link,1);assert.equal(matrix.scope.projected_national_references,1);assert.match(matrix.definition,/não é o total da BNCC/);
 assert.equal(matrix.rows[0].ufs.find(x=>x.uf==='SP')?.item_count,2);assert.equal(matrix.rows[0].ufs.find(x=>x.uf==='RJ')?.item_count,1);assert.equal(matrix.rows[0].ufs.find(x=>x.uf==='SP')?.cohort_limited,true);assert.ok(!Object.hasOwn(matrix.scope.column_filters,'curriculum'));
 const textual=await analyses({publication:edition.id,uf:'SP',curriculum:'test-source-SP',q:'frações'});assert.equal(textual.data.matrix.total,1);assert.equal(textual.data.matrix.scope.local_items_consulted,1);assert.equal(textual.data.matrix.rows[0].ufs.find(x=>x.uf==='SP')?.item_count,1);assert.equal(textual.data.matrix.rows[0].ufs.find(x=>x.uf==='RJ')?.item_count,1);
 const absent=await analyses({publication:edition.id,uf:'SP',q:'LOCAL-ONLY'});assert.equal(absent.data.matrix.total,0);assert.equal(absent.data.matrix.scope.local_items_without_identified_link,1);assert.match(absent.data.matrix.no_rows_reason??'',/não comprova ausência pedagógica/);
 const incompatible=await analyses({publication:edition.id,uf:'SP',curriculum:'test-source-RJ'});assert.equal(incompatible.data.matrix.total,0);assert.equal(incompatible.data.matrix.scope.comparable,false);assert.match(incompatible.data.matrix.no_rows_reason??'',/não ser comparável/);
 const national=await analyses({publication:edition.id,uf:'BR',curriculum:'test-source-BR'});assert.equal(national.data.matrix.total,1);assert.equal(national.data.matrix.scope.mode,'national_learning_inventory');assert.equal(national.data.matrix.rows[0].ufs.find(x=>x.uf==='RJ')?.item_count,1);
});

test('many-to-many comparison never promotes an unpaged local group member to national reference',{skip:!allowed},async()=>{
 const relation={...bundle.relations[0],id:'many-many-one-group',members:[...bundle.relations[0].members,{item_id:'rj-a',role:'source' as const,scope:'Documented local participant'}]};
 const edition={...bundle,id:'test-many-many-reference',relations:[relation]};await importBundle(edition,{makeDefault:true});
 const report=await compare({publication:edition.id,ufs:['SP','RJ'],limit:1});assert.deepEqual(report.data.shared_references.map(x=>x.item_id),['br-a']);assert.equal(report.data.shared_references[0].equivalence_established,false);
});


test('Portuguese search indexes joined PDF line-break words while preserving canonical hyphens and list markers',{skip:!allowed},async()=>{
 const broken=item('sp-pdf-word','SP','SP-WORD-BREAK',[6],'Desenvolver progres- sivamente as aprendizagens.');
 const compound=item('sp-compound','SP','SP-COMPOUND',[6],'Utilizar guarda-chuva em uma situação descrita.');
 const marker=item('sp-marker','SP','SP-MARKER',[6],'Resolver a - b em uma situação descrita.');
 const edition={...bundle,id:'test-portuguese-pdf-word-search',items:[...bundle.items,broken,compound,marker]};await importBundle(edition,{makeDefault:true});
 assert.equal((await searchLearnings({publication:edition.id,q:'progressivamente'})).data[0].id,broken.id);assert.equal((await searchLearnings({publication:edition.id,q:'progressiv'})).data[0].id,broken.id);assert.equal((await searchLearnings({publication:edition.id,q:'progres- sivamente'})).data[0].id,broken.id);
 assert.equal((await searchLearnings({publication:edition.id,q:'guarda-chuva'})).data[0].id,compound.id);assert.equal((await searchLearnings({publication:edition.id,q:'guardachuva'})).total,0);assert.ok(!(await searchLearnings({publication:edition.id,q:'ab'})).data.some(x=>x.id===marker.id));
 assert.equal((await getLearning(broken.id,{publication:edition.id})).data.text,broken.text);assert.equal((await getLearning(compound.id,{publication:edition.id})).data.text,compound.text);assert.equal((await getLearning(marker.id,{publication:edition.id})).data.text,marker.text);
});


test('documented age months intersect inclusive headers without inferring macro labels; relation and matrix filters retain the cut',{skip:!allowed},async()=>{
 const ageEvidence=[{source_id:'test-source-SP',page:1,printed_page:null,section:'Age header test fixture',excerpt:'0 A 1 ANO'}];
 const ageItem=(id:string,min:number|null,max:number|null,label:string):Learning=>({...item(id,'SP','AGE-TEST',null,'TEST FIXTURE — faixa etária '+id),kind:'experiencia_aprendizagem',code:null,positions:[{stage:'EI',component:null,area:null,years:null,year_label:null,age_group:'BEBÊS',age_label:label,age_min_months:min,age_max_months:max,age_evidence:min===null?[]:ageEvidence,age_interval_origin:'explicit_source_header_units_to_months',period:null}]});
 const early=ageItem('age-early',0,12,'0 A 1 ANO'),later=ageItem('age-later',12,18,'1 A 1 ANO E 6 MESES'),unknown=ageItem('age-unknown',null,null,'Faixa não delimitada');const unpositioned={...item('age-unpositioned','SP','AGE-UNKNOWN',null,'TEST FIXTURE — posição não documentada'),positions:[]};
 const edition={...bundle,id:'test-documented-age-months',sources:bundle.sources.map(source=>source.uf==='SP'?{...source,stages:['EI','EF'] as ('EI'|'EF')[]}:source),items:[...bundle.items,early,later,unknown,unpositioned],relations:[...bundle.relations,{...bundle.relations[0],id:'age-reference',members:[{item_id:early.id,role:'source' as const,scope:'Age fixture only'},{item_id:'br-a',role:'target' as const,scope:'Explicit synthetic reference'}]}]};await importBundle(edition,{makeDefault:true});
 const q={publication:edition.id,uf:'SP',stage:'EI',age_months:'0-6'};assert.deepEqual((await searchLearnings(q)).data.map(row=>row.id),[early.id]);assert.equal((await searchLearnings({...q,age_months:'12'})).total,2);assert.equal((await searchLearnings({...q,age_months:'19-24'})).total,0);assert.equal((await searchLearnings({...q,include_unknown_positions:true})).total,3);
 assert.equal((await searchLearnings({publication:edition.id,stage:'EI',age_group:'bebês'})).total,3);assert.equal((await searchLearnings({publication:edition.id,stage:'EI',age_group:'  0 a 1 ano  '})).total,1);assert.equal((await listRelations(q)).total,1);
 const report=await analyses(q);assert.equal(report.data.experience_items,1);assert.equal(report.data.learning_items,0);assert.equal(report.data.matrix.scope.column_filters.age_months,'0-6');assert.equal(Object.values(report.data.kind_categories).reduce((sum,count)=>sum+count,0),report.data.unique_items);
 const exported=JSON.parse((await exportData({publication:edition.id,age_months:'0-6'})).data.content);
 assert.notEqual(exported.id,edition.id);assert.equal(exported.parent_publication,edition.id);assert.equal(exported.publication_kind,'filtered_export');assert.equal(exported.national_release_ready,false);
 assert.equal(exported.export_manifest.matched_item_count,1);assert.deepEqual(new Set(exported.items.map((row:Learning)=>row.id)),new Set([early.id,'br-a']));assert.deepEqual(exported.relations.map((row:{id:string})=>row.id),['age-reference']);assert.equal(exported.sources.length,2);assert.ok(exported.coverage.every((row:{ready:boolean;reconciled:boolean;export_scope:string})=>row.ready===false&&row.reconciled===false&&row.export_scope));validateBundle(exported);
 const csv=await exportData({publication:edition.id,age_months:'0-6'},'csv');assert.equal(csv.data.record_count,1);assert.equal(csv.data.manifest.source_count,2);assert.match(csv.data.content,/Recorte; cobertura nacional/);
});


async function importPublishedFilterFixture(edition:Bundle) {
 await importBundle(edition,{makeDefault:false});
 const client=await pool.connect();
 try{await client.query('BEGIN');await publishVisibility(client,edition.id,{id:'test-runner',actor_type:'automated',reason:'Publicação isolada para teste de filtro'});await client.query('COMMIT');}
 catch(error){await client.query('ROLLBACK');throw error;}finally{client.release();}
}

test('age group opt-in includes only unknown labels and respects source stage', {skip:!allowed},async()=>{
 const positioned=(id:string,group:string|null,label:string|null,stage:'EI'|'EF'='EI'):Learning=>({...item(id,'SP','AGE-GROUP-'+id,null,'TEST FIXTURE — grupo '+id),positions:[{stage,component:null,area:null,years:null,year_label:null,age_group:group,age_label:label,period:null}]});
 const match=positioned('age-group-match','BEBÊS',null),labelMatch=positioned('age-label-match',null,'Bebês'),unknown=positioned('age-group-unknown',null,null),mismatch=positioned('age-group-other','CRIANÇAS PEQUENAS',null),wrongStage=positioned('age-group-wrong-stage',null,null,'EF');
 const empty={...item('age-group-empty','SP','AGE-GROUP-EMPTY',null,'TEST FIXTURE — grupo desconhecido'),positions:[]};
 const edition={...bundle,id:'test-age-group-unknown-opt-in',sources:bundle.sources.map(source=>source.uf==='SP'?{...source,stages:['EI'] as ('EI'|'EF')[]}:source),items:[match,labelMatch,unknown,mismatch,empty],relations:[]};
 // The differing stage is tested by a second source with that stage so bundle validation remains valid.
 const efSource={...bundle.sources.find(source=>source.uf==='SP')!,id:'test-age-group-ef',stages:['EF'] as ('EI'|'EF')[]};
 edition.sources.push(efSource);const efItem={...wrongStage,source_id:efSource.id,curriculum_id:efSource.id,evidence:wrongStage.evidence.map(e=>({...e,source_id:efSource.id}))};edition.items.push(efItem,{...efItem,id:'age-group-empty-wrong-stage',positions:[]});
 await importPublishedFilterFixture(edition);
 const q={publication:edition.id,uf:'SP',stage:'EI',age_group:'bebes'};
 assert.deepEqual(new Set((await searchLearnings(q)).data.map(row=>row.id)),new Set([match.id,labelMatch.id]));
 assert.deepEqual(new Set((await searchLearnings({...q,include_unknown_positions:true})).data.map(row=>row.id)),new Set([match.id,labelMatch.id,unknown.id,empty.id]));
});

test('year filter includes empty years only when unknown positions are requested',{skip:!allowed},async()=>{
 const local:Bundle={...bundle,id:'test-empty-years',items:[
  {...item('year-empty','SP','TEST-EMPTY',[],'Ano desconhecido na fonte.'),positions:[{stage:'EF',component:'Matemática',area:null,years:[],year_label:null,age_group:null,period:null}]},
  item('year-null','SP','TEST-NULL',null,'Ano não informado.'),
  item('year-match','SP','TEST-MATCH',[7],'Ano documentado.'),
  item('year-other','SP','TEST-OTHER',[8],'Outro ano documentado.'),
 ],relations:[],coverage:[]};
 await importPublishedFilterFixture(local);
 const q={publication:local.id,uf:'SP',stage:'EF',year:'7'};
 assert.deepEqual((await searchLearnings(q)).data.map(row=>row.id),['year-match']);
 assert.deepEqual(new Set((await searchLearnings({...q,include_unknown_positions:true})).data.map(row=>row.id)),new Set(['year-empty','year-null','year-match']));
});

test('analyses count each item once per label and each relation once across matching members', {skip:!allowed}, async()=>{
 const [national, firstLocal, ...otherItems]=bundle.items;
 const edition:Bundle={...bundle,id:'test-analyses-distinct-counts',items:[
  national,{...firstLocal,positions:[...firstLocal.positions,{...firstLocal.positions[0],period:'2º bimestre'}]},
  ...otherItems,{...item('no-position','RJ','TEST-NO-POSITION',null,'Registro sem posição.'),positions:[]},
 ]};
 await importBundle(edition,{makeDefault:true});
 const {data}=await analyses({publication:edition.id});
 assert.equal(data.unique_items,5);
 assert.equal(data.position_occurrences,5);
 assert.deepEqual(data.by_stage,[{value:'EF',count:4}]);
 assert.deepEqual(data.by_component,[{value:'Matemática',count:4}]);
 assert.deepEqual(data.by_year,[{value:'6º ao 9º',count:3},{value:null,count:1}]);
 assert.deepEqual(data.by_age,[{value:null,count:4}]);
 assert.equal(data.relations,2);
 const sp=await analyses({publication:edition.id,uf:'SP'});
 assert.equal(sp.data.relations,1);
 assert.deepEqual(sp.data.by_relation_type,[{value:'desdobramento',count:1}]);
});
