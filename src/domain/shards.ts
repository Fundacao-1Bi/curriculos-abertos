import { createReadStream } from 'node:fs';
import { realpath, stat } from 'node:fs/promises';
import { resolve,sep,isAbsolute } from 'node:path';
import { createHash } from 'node:crypto';
import { createGunzip } from 'node:zlib';
import { Transform } from 'node:stream';
import { pool } from '../db/client';
import type { Bundle,Learning,Relation } from '../shared/contracts';
import { validateBundle,importBundle,validateHierarchy } from './publication';
import { loadBundleFile,type BundleFileOptions } from './bundle-file';
import { DomainError } from './errors';
import { normalize } from './normalize';
import {validEvidence} from './record-contract';
import { publishVisibility } from './visibility';
import {schemaRootForBundleRoot,verifyPublicationSchema,type SchemaPinOptions} from './schema-pin';
import {verifyAMOCRPublicationTransition} from './ingestion-ocr-guard';
export interface ShardPart {kind:'items'|'relations';path:string;sha256:string;bytes:number;decoded_sha256:string;decoded_bytes:number;records:number;}
export interface ShardedManifest extends Omit<Bundle,'items'|'relations'> {format:'curriculos-abertos/sharded-v1';id:string;schema_version:string;created_at:string;extraction_revision:string;mapping_revision:string;sources:Bundle['sources'];coverage:unknown[];changelog:unknown[];item_count:number;relation_count:number;parts:ShardPart[];}
const MAX_PART_BYTES=32*1024*1024,MAX_DECODED=20*1024*1024,MAX_RECORD=8*1024*1024;
const validHash=(v:unknown)=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
function header(m:ShardedManifest):Bundle {const value={...m,items:[],relations:[]} as unknown as Bundle;delete value.item_count;delete value.relation_count;return value;}
export function validateShardedManifest(value:unknown):asserts value is ShardedManifest {
 const m=value as ShardedManifest;if(!m||m.format!=='curriculos-abertos/sharded-v1')throw new DomainError(422,'INVALID_SHARDED_FORMAT','Formato de manifesto não suportado.');
 if(Object.hasOwn(m,'items')||Object.hasOwn(m,'relations'))throw new DomainError(422,'SHARDED_METADATA_ONLY','Manifesto não pode embutir coleções de registros.');
 validateBundle(header(m));
 if(!Number.isSafeInteger(m.item_count)||m.item_count<0||m.item_count>1_000_000||!Number.isSafeInteger(m.relation_count)||m.relation_count<0||m.relation_count>5_000_000||!Array.isArray(m.parts)||m.parts.length>10000)throw new DomainError(422,'INVALID_SHARD_COUNTS','Contagens ou partes inválidas.');
 const seen=new Set<string>();for(const p of m.parts){if(!p||!['items','relations'].includes(p.kind)||typeof p.path!=='string'||isAbsolute(p.path)||p.path.split('/').includes('..')||!p.path.endsWith('.jsonl.gz')||seen.has(p.path)||!validHash(p.sha256)||!validHash(p.decoded_sha256)||!Number.isSafeInteger(p.bytes)||p.bytes<1||p.bytes>MAX_PART_BYTES||!Number.isSafeInteger(p.decoded_bytes)||p.decoded_bytes<1||p.decoded_bytes>MAX_DECODED||!Number.isSafeInteger(p.records)||p.records<1||p.records>5000)throw new DomainError(422,'INVALID_SHARD','Parte inválida ou excede limites documentados.');seen.add(p.path);}
 for(const kind of ['items','relations'] as const)if(m.parts.filter(p=>p.kind===kind).reduce((n,p)=>n+p.records,0)!==(kind==='items'?m.item_count:m.relation_count))throw new DomainError(422,'INVALID_SHARD_COUNTS','Contagem das partes difere do manifesto.');
}
export interface ShardPathOptions {logicalBundlePaths?:boolean;}
async function verifiedPath(part:ShardPart,root:string,options:ShardPathOptions={}) {const base=await realpath(root);let candidate:string;
 if(options.logicalBundlePaths){const prefix='data/bundles/',suffix=part.path.startsWith(prefix)?part.path.slice(prefix.length):'';if(!suffix||suffix.includes('\\')||suffix.split('/').some(component=>!component||component==='.'||component==='..'))throw new DomainError(422,'SHARD_PATH_ESCAPE','Caminho lógico de parte inválido.');candidate=resolve(base,suffix);}
 else candidate=!isAbsolute(part.path)&&part.path.startsWith('data/bundles/')&&schemaRootForBundleRoot(root)===resolve(root,'../schema')?resolve(root,'../..',part.path):resolve(part.path);
 const path=await realpath(candidate);if(!path.startsWith(base+sep))throw new DomainError(422,'SHARD_PATH_ESCAPE','Parte fora da raiz permitida.');const info=await stat(path);if(!info.isFile()||info.size!==part.bytes||info.size>MAX_PART_BYTES)throw new DomainError(422,'SHARD_SIZE_MISMATCH','Tamanho da parte divergente.');const hash=createHash('sha256');for await(const chunk of createReadStream(path))hash.update(chunk);if(hash.digest('hex')!==part.sha256)throw new DomainError(422,'SHARD_CHECKSUM_MISMATCH','Checksum da parte comprimida divergente.');return path;}
/** Each pass validates compressed bytes before streaming the bounded decoded JSONL. */
export async function* shardRecords(part:ShardPart,root='data/bundles',onDecodedChunk?:(chunk:Buffer)=>void,options:ShardPathOptions={}):AsyncGenerator<Learning|Relation> {
 const path=await verifiedPath(part,root,options);let decodedBytes=0,records=0;const hash=createHash('sha256');
 const meter=new Transform({transform(chunk:Buffer,_encoding,callback){decodedBytes+=chunk.length;if(decodedBytes>part.decoded_bytes||decodedBytes>MAX_DECODED){callback(new Error('Parte descomprimida excede limite.'));return;}try{onDecodedChunk?.(chunk);hash.update(chunk);callback(null,chunk);}catch(error){callback(error as Error);}}});
 const source=createReadStream(path),gzip=createGunzip();source.on('error',e=>meter.destroy(e));gzip.on('error',e=>meter.destroy(e));const decoded=source.pipe(gzip).pipe(meter);
 // JSONL is delimited by byte LF, never by Unicode paragraph/line separators inside JSON strings.
 const utf8=new TextDecoder('utf-8',{fatal:true});let pieces:Buffer[]=[],lineBytes=0;
 const consume=(piece:Buffer)=>{lineBytes+=piece.length;if(lineBytes>MAX_RECORD)throw new DomainError(422,'SHARD_RECORD_TOO_LARGE','Registro excede limite de 8 MiB.');pieces.push(piece);};
 const parse=()=>{if(!lineBytes)throw new DomainError(422,'EMPTY_SHARD_RECORD','Linha vazia não permitida em parte.');const line=pieces.length===1?pieces[0]:Buffer.concat(pieces,lineBytes);pieces=[];lineBytes=0;records++;if(records>part.records)throw new DomainError(422,'SHARD_RECORD_COUNT_MISMATCH','Mais registros que o manifesto.');return JSON.parse(utf8.decode(line)) as Learning|Relation;};
 try{for await(const value of decoded){const chunk=value as Buffer;let start=0,index:number;while((index=chunk.indexOf(0x0a,start))>=0){consume(chunk.subarray(start,index));yield parse();start=index+1;}if(start<chunk.length)consume(chunk.subarray(start));}if(lineBytes)yield parse();if(decodedBytes!==part.decoded_bytes||hash.digest('hex')!==part.decoded_sha256||records!==part.records)throw new DomainError(422,'SHARD_DECODED_MISMATCH','Hash, tamanho ou contagem JSONL divergente.');}
 finally{source.destroy();gzip.destroy();meter.destroy();}
}

export function validateRelations(rows:Relation[],sources:Set<string>,items:Set<string>,seen:Set<string>) {
 for(const r of rows){if(!r||typeof r.id!=='string'||!r.id||r.id.length>500||seen.has(r.id))throw new DomainError(422,'DUPLICATE_RELATION','Relação duplicada.');seen.add(r.id);for(const key of ['relation_type','origin','technical_validation_status','pedagogical_review_status','publication_status','method'] as const)if(typeof r[key]!=='string'||!r[key])throw new DomainError(422,'INVALID_RELATION',`Dimensão ausente: ${key}`);if(!Array.isArray(r.members)||!r.members.some(m=>m.role==='source')||!r.members.some(m=>m.role==='target'))throw new DomainError(422,'INVALID_RELATION','Relação sem direção.');const members=new Set<string>();for(const member of r.members){if(!items.has(member.item_id)||!['source','target'].includes(member.role)||typeof member.scope!=='string'||members.has(member.item_id+':'+member.role))throw new DomainError(422,'DANGLING_MEMBER','Membro inválido ou repetido.');members.add(member.item_id+':'+member.role);}if(!Array.isArray(r.evidence)||r.evidence.some(e=>!validEvidence(e,sources)))throw new DomainError(422,'INVALID_RELATION_EVIDENCE','Evidência de relação inválida.');if(r.review_events!==undefined){if(!Array.isArray(r.review_events)||r.review_events.some(e=>!e||!['human','automated'].includes(e.actor_type)||typeof e.actor_id!=='string'||!e.actor_id))throw new DomainError(422,'INVALID_REVIEW_ACTOR','Revisão exige ator real.');}if(/human|humana/.test(r.pedagogical_review_status)&&(!Array.isArray(r.review_events)||!r.review_events.some(e=>e.actor_type==='human')))throw new DomainError(422,'UNSUPPORTED_HUMAN_REVIEW','Revisão humana não demonstrada.');}
}
async function* batches(part:ShardPart,root:string,onDecodedChunk?:(chunk:Buffer)=>void,options:ShardPathOptions={}) {let batch:(Learning|Relation)[]=[];for await(const row of shardRecords(part,root,onDecodedChunk,options)){batch.push(row);if(batch.length>=250){yield batch;batch=[];}}if(batch.length)yield batch;}
export async function verifyShardedManifest(manifest:ShardedManifest,root='data/bundles',options:SchemaPinOptions&ShardPathOptions={}) {
 validateShardedManifest(manifest);const schema=await verifyPublicationSchema(manifest,{schemaRoot:options.schemaRoot??schemaRootForBundleRoot(root)});for(const source of manifest.sources)schema.validate('Source',source);const ids=new Set<string>(),relationIds=new Set<string>(),parents=new Map<string,string>();const sources=new Set(manifest.sources.map(s=>s.id));const itemHash=createHash('sha256'),relationHash=createHash('sha256');
 for(const part of manifest.parts.filter(p=>p.kind==='items'))for await(const batch of batches(part,root,chunk=>itemHash.update(chunk),options)){const items=batch as Learning[];if(items.some(i=>!i||!Object.hasOwn(i,'parent_id')||(i.parent_id!==null&&typeof i.parent_id!=='string')))throw new DomainError(422,'INVALID_PARENT','Hierarquia deve ser texto ou nula.');validateBundle({...header(manifest),items:items.map(i=>({...i,parent_id:null}))});for(const item of items){schema.validate('Learning',item);if(ids.has(item.id)||item.parent_id===item.id)throw new DomainError(422,'DUPLICATE_ITEM','ID duplicado ou hierarquia reflexiva.');ids.add(item.id);if(item.parent_id)parents.set(item.id,item.parent_id);}}
 validateHierarchy(parents,ids);
 for(const part of manifest.parts.filter(p=>p.kind==='relations'))for await(const batch of batches(part,root,chunk=>relationHash.update(chunk),options)){for(const relation of batch)schema.validate('Relation',relation);validateRelations(batch as Relation[],sources,ids,relationIds);}
 const identity=manifest.content_identity as {items_jsonl_sha256?:string;relations_jsonl_sha256?:string}|undefined;const actualItems=itemHash.digest('hex'),actualRelations=relationHash.digest('hex');if(identity?.items_jsonl_sha256&&identity.items_jsonl_sha256!==actualItems||identity?.relations_jsonl_sha256&&identity.relations_jsonl_sha256!==actualRelations)throw new DomainError(422,'COLLECTION_CHECKSUM_MISMATCH','Identidade da coleção JSONL divergente.');
 if(ids.size!==manifest.item_count||relationIds.size!==manifest.relation_count)throw new DomainError(422,'SHARD_RECORD_COUNT_MISMATCH','Contagem global divergente.');
 return{item_count:ids.size,relation_count:relationIds.size,source_count:sources.size};
}
async function sameShardedPublication(client:import('pg').PoolClient,id:string,manifest:ShardedManifest,root:string,options:ShardPathOptions={}) {
 const omitted=['items','relations','sources','parts','format','storage_format','content_identity','source_content_identity','export_source_content_identity','transcode_provenance','item_count','relation_count','source_count'];
 const incoming=Object.fromEntries(Object.entries(manifest).filter(([key])=>!omitted.includes(key)));
 const old=await client.query('SELECT item_count,source_count,relation_count,(payload - $2::text[])=$3::jsonb AS same_metadata FROM publications WHERE id=$1',[id,omitted,JSON.stringify(incoming)]);const row=old.rows[0];if(!row||row.item_count!==manifest.item_count||row.relation_count!==manifest.relation_count||row.source_count!==manifest.sources.length||!row.same_metadata)return false;
 const matching=async(table:'sources'|'items'|'relations',batch:{id:string}[])=>{const result=await client.query(`SELECT count(*)::int count FROM jsonb_to_recordset($2::jsonb) AS v(id text,payload jsonb) JOIN ${table} x ON x.publication_id=$1 AND x.id=v.id AND x.payload=v.payload`,[id,JSON.stringify(batch.map(payload=>({id:payload.id,payload})))]);return result.rows[0].count===batch.length;};
 for(let offset=0;offset<manifest.sources.length;offset+=100)if(!await matching('sources',manifest.sources.slice(offset,offset+100)))return false;
 for(const part of manifest.parts)for await(const batch of batches(part,root,undefined,options))if(!await matching(part.kind,batch))return false;return true;
}

/** Compare a prepared sharded artifact with every persisted relational representation. */
export async function verifyShardedPublicationInDatabase(client:import('pg').PoolClient,manifest:ShardedManifest,manifestSha256:string,root='data/bundles',options:ShardPathOptions={}){
 if(!/^[a-f0-9]{64}$/.test(manifestSha256))return false;
 const publication=(await client.query(`SELECT id,sha256,artifact_manifest_sha256,item_count,source_count,relation_count,
  (payload - 'storage_format' = $2::jsonb) AS same_payload
  FROM publications WHERE id=$1`,[manifest.id,JSON.stringify(manifest)])).rows[0];
 if(!publication||publication.sha256!==manifestSha256||publication.artifact_manifest_sha256!==manifestSha256||publication.item_count!==manifest.item_count||publication.source_count!==manifest.sources.length||publication.relation_count!==manifest.relation_count||publication.same_payload!==true)return false;
 const counts=(await client.query(`SELECT
  (SELECT count(*)::int FROM sources WHERE publication_id=$1) AS sources,
  (SELECT count(*)::int FROM items WHERE publication_id=$1) AS items,
  (SELECT count(*)::int FROM relations WHERE publication_id=$1) AS relations,
  (SELECT count(*)::int FROM relation_members WHERE publication_id=$1) AS members,
  (SELECT count(*)::int FROM publication_coverage WHERE publication_id=$1) AS coverage`,[manifest.id])).rows[0];
 if(counts.sources!==manifest.sources.length||counts.items!==manifest.item_count||counts.relations!==manifest.relation_count||counts.coverage!==manifest.coverage.length)return false;
 const matchingSources=async(rows:{id:string}[])=>{
  const result=await client.query(`SELECT count(*)::int AS count FROM jsonb_to_recordset($2::jsonb) AS v(id text,payload jsonb)
   JOIN sources x ON x.publication_id=$1 AND x.id=v.id AND x.payload=v.payload`,[manifest.id,JSON.stringify(rows.map(payload=>({id:payload.id,payload})))]);
  return result.rows[0].count===rows.length;
 };
 for(let offset=0;offset<manifest.sources.length;offset+=100)if(!await matchingSources(manifest.sources.slice(offset,offset+100)))return false;
 const matchingItems=async(rows:Learning[])=>{
  const values=rows.map(item=>({...item,normalized_text:normalize(item.text),payload:item}));
  const result=await client.query(`SELECT count(*)::int AS count FROM jsonb_to_recordset($2::jsonb) AS v(
   id text,uf text,curriculum_id text,source_id text,code text,text text,normalized_text text,kind text,positions jsonb,evidence jsonb,payload jsonb)
   JOIN items x ON x.publication_id=$1 AND x.id=v.id AND x.uf=v.uf AND x.curriculum_id=v.curriculum_id
    AND x.source_id=v.source_id AND x.code IS NOT DISTINCT FROM v.code AND x.text=v.text
    AND x.normalized_text=v.normalized_text AND x.kind=v.kind AND x.positions=v.positions
    AND x.evidence=v.evidence AND x.payload=v.payload`,[manifest.id,JSON.stringify(values)]);
  return result.rows[0].count===rows.length;
 };
 const matchingRelations=async(rows:Relation[])=>{
  const values=rows.map(relation=>({...relation,payload:relation}));
  const result=await client.query(`SELECT count(*)::int AS count FROM jsonb_to_recordset($2::jsonb) AS v(
   id text,relation_type text,origin text,technical_validation_status text,pedagogical_review_status text,publication_status text,payload jsonb)
   JOIN relations x ON x.publication_id=$1 AND x.id=v.id AND x.relation_type=v.relation_type
    AND x.origin=v.origin AND x.technical_validation_status=v.technical_validation_status
    AND x.pedagogical_review_status=v.pedagogical_review_status AND x.publication_status=v.publication_status AND x.payload=v.payload`,[manifest.id,JSON.stringify(values)]);
  return result.rows[0].count===rows.length;
 };
 const matchingMembers=async(rows:{relation_id:string;item_id:string;role:string;scope:string}[])=>{
  if(!rows.length)return true;
  const result=await client.query(`SELECT count(*)::int AS count FROM jsonb_to_recordset($2::jsonb) AS v(relation_id text,item_id text,role text,scope text)
   JOIN relation_members x ON x.publication_id=$1 AND x.relation_id=v.relation_id AND x.item_id=v.item_id AND x.role=v.role AND x.scope=v.scope`,[manifest.id,JSON.stringify(rows)]);
  return result.rows[0].count===rows.length;
 };
 let expectedMembers=0;
 for(const part of manifest.parts){
  for await(const batch of batches(part,root,undefined,options)){
   if(part.kind==='items'){if(!await matchingItems(batch as Learning[]))return false;continue;}
   const relations=batch as Relation[],members=relations.flatMap(relation=>relation.members.map(member=>({relation_id:relation.id,item_id:member.item_id,role:member.role,scope:member.scope})));
   expectedMembers+=members.length;
   if(!await matchingRelations(relations))return false;
   for(let offset=0;offset<members.length;offset+=500)if(!await matchingMembers(members.slice(offset,offset+500)))return false;
  }
 }
 if(counts.members!==expectedMembers)return false;
 for(let offset=0;offset<manifest.coverage.length;offset+=200){
  const values=manifest.coverage.slice(offset,offset+200).map((payload,index)=>{const row=payload as Record<string,unknown>;return{row_index:offset+index+1,uf:row.uf??null,stage:row.stage??null,component:row.component??null,payload};});
  const result=await client.query(`SELECT count(*)::int AS count FROM jsonb_to_recordset($2::jsonb) AS v(row_index integer,uf text,stage text,component text,payload jsonb)
   JOIN publication_coverage x ON x.publication_id=$1 AND x.row_index=v.row_index
    AND x.uf IS NOT DISTINCT FROM v.uf AND x.stage IS NOT DISTINCT FROM v.stage AND x.component IS NOT DISTINCT FROM v.component AND x.payload=v.payload`,[manifest.id,JSON.stringify(values)]);
  if(result.rows[0].count!==values.length)return false;
 }
 return true;
}

export async function importShardedManifest(manifest:ShardedManifest,manifestSha256:string,options:{root?:string;makeDefault?:boolean}&SchemaPinOptions&ShardPathOptions={}) {
 if(!validHash(manifestSha256))throw new DomainError(422,'INVALID_MANIFEST_HASH','Checksum do manifesto obrigatório.');const root=options.root??'data/bundles';
 const verified=await verifyShardedManifest(manifest,root,options);const client=await pool.connect();let already_imported=false;
 try{await client.query('BEGIN');await client.query('SELECT pg_advisory_xact_lock(81726354)');const old=await client.query('SELECT sha256,storage_format FROM publications WHERE id=$1',[manifest.id]);if(old.rowCount){if(old.rows[0].sha256!==manifestSha256&&!await sameShardedPublication(client,manifest.id,manifest,root,options))throw new DomainError(409,'IMMUTABLE_PUBLICATION','ID já existe com conteúdo diferente.');already_imported=true;}
 else{const metadata={...manifest,storage_format:'relational-v1'};await client.query('INSERT INTO publications(id,schema_version,created_at,extraction_revision,mapping_revision,sha256,item_count,source_count,relation_count,payload,storage_format,artifact_manifest_sha256) VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10::jsonb,$11,$6)',[manifest.id,manifest.schema_version,manifest.created_at,manifest.extraction_revision,manifest.mapping_revision,manifestSha256,manifest.item_count,manifest.sources.length,manifest.relation_count,JSON.stringify(metadata),'relational-v1']);
 await client.query('INSERT INTO publication_metadata(publication_id,changelog,payload) VALUES($1,$2::jsonb,$3::jsonb)',[manifest.id,JSON.stringify(manifest.changelog),JSON.stringify({publication_kind:manifest.publication_kind??null,coverage_statement:manifest.coverage_statement??null,national_release_ready:manifest.national_release_ready??false})]);
 await client.query(`INSERT INTO publication_coverage(publication_id,row_index,uf,stage,component,payload) SELECT $1,x.row_index,x.uf,x.stage,x.component,x.payload FROM jsonb_to_recordset($2::jsonb) AS x(row_index integer,uf text,stage text,component text,payload jsonb)`,[manifest.id,JSON.stringify(manifest.coverage.map((payload,index)=>{const row=payload as Record<string,unknown>;return{row_index:index+1,uf:row.uf??null,stage:row.stage??null,component:row.component??null,payload};}))]);
 for(const source of manifest.sources)await client.query('INSERT INTO sources(publication_id,id,uf,payload) VALUES($1,$2,$3,$4::jsonb)',[manifest.id,source.id,source.uf,JSON.stringify(source)]);
 for(const part of manifest.parts.filter(p=>p.kind==='items'))for await(const rows of batches(part,root,undefined,options)){const batch=rows as Learning[];await client.query(`INSERT INTO items(publication_id,id,uf,curriculum_id,source_id,code,text,normalized_text,kind,positions,evidence,payload) SELECT $1,x.id,x.uf,x.curriculum_id,x.source_id,x.code,x.text,x.normalized_text,x.kind,x.positions,x.evidence,x.payload FROM jsonb_to_recordset($2::jsonb) AS x(id text,uf text,curriculum_id text,source_id text,code text,text text,normalized_text text,kind text,positions jsonb,evidence jsonb,payload jsonb)`,[manifest.id,JSON.stringify(batch.map(item=>({...item,normalized_text:normalize(item.text),payload:item})))]);}
 for(const part of manifest.parts.filter(p=>p.kind==='relations'))for await(const rows of batches(part,root,undefined,options)){const batch=rows as Relation[];await client.query(`INSERT INTO relations(publication_id,id,relation_type,origin,technical_validation_status,pedagogical_review_status,publication_status,payload) SELECT $1,x.id,x.relation_type,x.origin,x.technical_validation_status,x.pedagogical_review_status,x.publication_status,x.payload FROM jsonb_to_recordset($2::jsonb) AS x(id text,relation_type text,origin text,technical_validation_status text,pedagogical_review_status text,publication_status text,payload jsonb)`,[manifest.id,JSON.stringify(batch.map(r=>({...r,payload:r})))]);await client.query(`INSERT INTO relation_members(publication_id,relation_id,item_id,role,scope) SELECT $1,x.relation_id,x.item_id,x.role,x.scope FROM jsonb_to_recordset($2::jsonb) AS x(relation_id text,item_id text,role text,scope text)`,[manifest.id,JSON.stringify(batch.flatMap(r=>r.members.map(m=>({...m,relation_id:r.id}))))]);}}
 if(options.makeDefault){const previous=await client.query('SELECT publication_id FROM current_publication WHERE singleton=true FOR UPDATE');const metadata=manifest as unknown as {update_scope?:{raw_artifact_sha256?:unknown}};const rawSha=metadata.update_scope?.raw_artifact_sha256;await verifyAMOCRPublicationTransition(client,previous.rows[0]?.publication_id??null,manifest.id,typeof rawSha==='string'?rawSha:undefined);await publishVisibility(client,manifest.id,{id:'sharded-data-import',actor_type:'automated',reason:'Importação explícita após verificação integral das partes; exposição pública. Não constitui revisão pedagógica.'});await client.query('INSERT INTO current_publication(singleton,publication_id) VALUES(true,$1) ON CONFLICT(singleton) DO UPDATE SET publication_id=excluded.publication_id',[manifest.id]);if(previous.rows[0]?.publication_id!==manifest.id)await client.query('INSERT INTO publication_events(publication_id,previous_id,actor_id,actor_type,reason) VALUES($1,$2,$3,$4,$5)',[manifest.id,previous.rows[0]?.publication_id??null,'sharded-data-import','automated','Todos os shards, schemas e referências foram verificados antes da promoção transacional. Não constitui revisão pedagógica.']);}
 await client.query('COMMIT');return{id:manifest.id,sha256:old.rows[0]?.sha256??manifestSha256,already_imported,...verified,storage_format:old.rows[0]?.storage_format??'relational-v1'};
 }catch(error){await client.query('ROLLBACK');throw error;}finally{client.release();}
}
export async function importArtifactFile(filename:string,options:BundleFileOptions&ShardPathOptions&{makeDefault?:boolean;streamSnapshot?:boolean;cacheRoot?:string}={}) {
 const info=await stat(filename);const manifestName=/\.manifest\.json(?:\.gz)?$/.test(filename),schemaRoot=options.schemaRoot??schemaRootForBundleRoot(options.root);
 if(options.streamSnapshot||!manifestName&&(filename.endsWith('.gz')||info.size>32*1024*1024)){
  const {convertSnapshotFileToShards}=await import('./json-snapshot-file');const converted=await convertSnapshotFileToShards(filename,options);
  const result=await importShardedManifest(converted.manifest,converted.manifest_sha256,{root:converted.root,schemaRoot,makeDefault:options.makeDefault});
  return{...result,...converted.input,compressed:filename.endsWith('.gz'),import_method:'snapshot-json-stream',transcoded_manifest_sha256:converted.manifest_sha256};
 }
 const artifact=await loadBundleFile(filename,options);const result=(artifact.bundle as unknown as {format?:string}).format==='curriculos-abertos/sharded-v1'?await importShardedManifest(artifact.bundle as unknown as ShardedManifest,artifact.file_sha256,{root:options.root,schemaRoot,makeDefault:options.makeDefault,logicalBundlePaths:options.logicalBundlePaths}):await importBundle(artifact.bundle,{schemaRoot,makeDefault:options.makeDefault});
 return{...result,file_sha256:artifact.file_sha256,decoded_sha256:artifact.decoded_sha256,bytes:artifact.bytes,decoded_bytes:artifact.decoded_bytes,compressed:artifact.compressed,import_method:'bounded-artifact'};
}
