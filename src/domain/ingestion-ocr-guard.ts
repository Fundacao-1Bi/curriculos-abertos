/** Transaction-scoped verifier for AM component objectives with derived OCR.
 * It checks the exact JSONB payloads that will feed ingestion_items. This is a
 * supplemental validation, not a claim that other OCR records are reconciled.
 */
import {createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {existsSync,readFileSync} from 'node:fs';
import {isAbsolute,relative,resolve,sep} from 'node:path';
import {DomainError} from './errors';

const FILES=['pipeline/ingestion_ocr_guard.py','pipeline/progressive_ocr.py','pipeline/ingest.py','src/domain/ingestion-ocr-guard.ts','src/domain/bundle-file.ts','src/domain/publication.ts','src/domain/shards.ts','src/domain/ingestion-update.ts'];
const digest=(bytes:string|Buffer)=>createHash('sha256').update(bytes).digest('hex');
function canonical(value:unknown):string {
 if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
 if(value&&typeof value==='object')return '{'+Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([key,item])=>JSON.stringify(key)+':'+canonical(item)).join(',')+'}';
 const encoded=JSON.stringify(value);if(encoded===undefined)throw new DomainError(422,'OCR_GUARD_INPUT_INVALID','Valor não serializável na entrada OCR.');return encoded;
}
const loaded=Object.fromEntries(FILES.map(path=>[path,digest(readFileSync(path))]));
const inputLimit=16*1024*1024;
export const AM_OCR_SOURCE='am-rca-em';
export interface TransactionOCRRow {payload:Record<string,unknown>;changed:boolean}
export interface TransactionOCRProof {version:'am-derived-ocr-transaction-v1';raw_artifact_sha256:string;target_artifact_sha256:string|null;base_artifact_sha256:string|null;input_sha256:string;validator_sha256:string;runtime:{python:string;pymupdf:string};source_item_count:number;changed_count:number;checked_item_ids:string[];}
const P176_IDS=['r1-biologia','r1-fisica','r1-quimica','r2-biologia','r2-fisica','r2-quimica'].map(key=>`ca:${AM_OCR_SOURCE}:section:am-em-p176-${key}`);
const P176_KEYS=P176_IDS.map(id=>id.slice(`ca:${AM_OCR_SOURCE}:section:`.length));
const P176_TEXTS=[
 'Analisar os processos bioquímicos que sustentam a vida na terra, presentes em todos os seres fotossintetizantes.',
 'Analisar o princípio de conservação da energia mecânica e o princípio de conservação da quantidade de movimento.',
 'Analisar fenômenos químicos por meio da observação de evidências e dados qualitativos e quantitativos para explicá-los por meio de equações químicas balanceadas.',
 'Compreender os fenômenos biológicos nos aspectos fundamentais da fisiologia vegetal.',
 'Compreender os fenômenos envolvendo principalmente os processos de propagação de calor e as variações de temperatura e pressão presentes em máquinas térmicas utilizadas no cotidiano para aquecer, resfriar ou gerar movimento.',
 'Construir um calorímetro e determinar a quantidade de calor e a entalpia de reações químicas'
];
function isP176Item(value:Record<string,unknown>){
 const evidence=Array.isArray(value.evidence)?value.evidence as Record<string,unknown>[]:[];
 const positions=Array.isArray(value.positions)?value.positions as Record<string,unknown>[]:[];
 return P176_IDS.includes(String(value.id))||P176_KEYS.includes(String(value.structural_key))
  ||P176_TEXTS.includes(String(value.text))
  ||evidence.some(row=>row.method==='existing-ocr-spatial-derivation-with-independent-primary-raster-review'&&row.page===176)
  ||value.kind==='objetivo_aprendizagem'&&positions.some(row=>row.stage==='EM'&&['Biologia','Física','Química'].includes(String(row.component)))&&evidence.some(row=>row.page===176);
}
function runtimeHash(){
 const actual=Object.fromEntries(FILES.map(path=>[path,digest(readFileSync(path))]));
 if(JSON.stringify(actual)!==JSON.stringify(loaded))throw new DomainError(409,'OCR_GUARD_RUNTIME_CHANGED','Código de validação OCR mudou durante a execução; reinicie o processo.');
 return digest(JSON.stringify(actual));
}
export function assertOCRGuardRuntime(expected:string){if(runtimeHash()!==expected)throw new DomainError(409,'OCR_GUARD_RUNTIME_CHANGED','Código de validação OCR mudou durante a operação.');}
async function readPinnedRawP176(scope:Record<string,unknown>,rawSha256:string){
 const targetIds=Array.isArray(scope.target_source_ids)?scope.target_source_ids:[];
 if(!targetIds.includes(AM_OCR_SOURCE))return{items:[],source:undefined};
 const artifactRelative=scope.raw_artifact_path,rootRelative=scope.raw_bundle_root_path;
 if(typeof artifactRelative!=='string'||!artifactRelative||isAbsolute(artifactRelative)||typeof rootRelative!=='string'||!rootRelative||isAbsolute(rootRelative))throw new DomainError(422,'AM_OCR_RAW_PATH_MISSING','O candidato não fixa caminhos relativos para o recibo RAW.');
 const workspace=resolve('.'),root=resolve(workspace,rootRelative),filename=resolve(workspace,artifactRelative);
 const inside=(parent:string,path:string)=>{const rel=relative(parent,path);return rel!==''&&rel!=='..'&&!rel.startsWith('..'+sep)&&!isAbsolute(rel);};
 if(!inside(workspace,root)||!inside(root,filename))throw new DomainError(422,'AM_OCR_RAW_PATH_ESCAPE','O caminho RAW saiu da raiz fixada do bundle.');
 const {loadBundleFile}=await import('./bundle-file');
 const loaded=await loadBundleFile(filename,{root,expected:{sha256:rawSha256}}) as {bundle:Record<string,unknown>;file_sha256:string};
 const raw=loaded.bundle,target=raw.target_source_ids;
 if(loaded.file_sha256!==rawSha256||raw.id!==scope.raw_publication||raw.publication_kind!=='source_update_receipt'||!Array.isArray(target)||!target.includes(AM_OCR_SOURCE))throw new DomainError(409,'AM_OCR_RAW_RECEIPT_MISMATCH','O artefato RAW não corresponde ao recibo/fonte pinados pelo candidato.');
 const sources=Array.isArray(raw.sources)?raw.sources as Record<string,unknown>[]:[],sourceRows=sources.filter(row=>row.id===AM_OCR_SOURCE);
 if(sourceRows.length!==1)throw new DomainError(422,'AM_OCR_RAW_SOURCE_MISSING','O recibo RAW não contém uma fonte AM única.');
 const found:Record<string,unknown>[]=[];
 if(raw.format==='curriculos-abertos/sharded-v1'){
  const {shardRecords}=await import('./shards');
  if(!Array.isArray(raw.parts))throw new DomainError(422,'AM_OCR_RAW_SHARDS_INVALID','O recibo RAW não declara as partes de itens.');
  for(const part of raw.parts as {kind:'items'|'relations';path:string;sha256:string;bytes:number;decoded_sha256:string;decoded_bytes:number;records:number}[]){
   if(part.kind!=='items')continue;
   for await(const value of shardRecords(part,root,undefined,{logicalBundlePaths:scope.raw_logical_bundle_paths===true})){
    const item=value as Record<string,unknown>;
    if(item.source_id===AM_OCR_SOURCE&&isP176Item(item))found.push(item);
   }
  }
 }else if(Array.isArray(raw.items)){
  for(const value of raw.items){if(value&&typeof value==='object'&&!Array.isArray(value)){const item=value as Record<string,unknown>;if(item.source_id===AM_OCR_SOURCE&&isP176Item(item))found.push(item);}}
 }else throw new DomainError(422,'AM_OCR_RAW_FORMAT_UNSUPPORTED','Formato do recibo RAW não pode ser revalidado.');
 return{items:found,source:sourceRows[0]};
}
export async function verifyAMTransactionOCR(source:Record<string,unknown>,items:TransactionOCRRow[],rawSha256:string,signal?:AbortSignal,targetArtifactSha256?:string,baseArtifactSha256?:string):Promise<TransactionOCRProof>{
 signal?.throwIfAborted();
 if(source.id!==AM_OCR_SOURCE||!/^[a-f0-9]{64}$/.test(rawSha256)||targetArtifactSha256!==undefined&&!/^[a-f0-9]{64}$/.test(targetArtifactSha256)||baseArtifactSha256!==undefined&&!/^[a-f0-9]{64}$/.test(baseArtifactSha256))throw new DomainError(422,'OCR_GUARD_INPUT_INVALID','Fonte ou pin de recibo OCR inválido.');
 const runtime=runtimeHash(),bytes=Buffer.from(canonical({source,items,target_artifact_sha256:targetArtifactSha256??null,base_artifact_sha256:baseArtifactSha256??null}));
 if(bytes.length>inputLimit)throw new DomainError(422,'OCR_GUARD_INPUT_TOO_LARGE','Itens para validação OCR excedem o limite seguro.');
 const python=process.env.PIPELINE_PYTHON||process.env.PYTHON_BIN||(existsSync('var/venv-pipeline/bin/python')?resolve('var/venv-pipeline/bin/python'):'python3');
 const output=await new Promise<string>((accept,reject)=>{
  const child=spawn(python,['pipeline/ingestion_ocr_guard.py'],{stdio:['pipe','pipe','pipe']});let out='',err='',failure:unknown,killer:NodeJS.Timeout|undefined;
  const stop=(error:unknown)=>{failure??=error;if(child.exitCode!==null)return;child.kill('SIGTERM');if(!killer){killer=setTimeout(()=>child.kill('SIGKILL'),5000);killer.unref();}};
  const onAbort=()=>stop(signal?.reason??new Error('Validação OCR cancelada.'));
  signal?.addEventListener('abort',onAbort,{once:true});if(signal?.aborted)onAbort();
  const timer=setTimeout(()=>stop(new Error('Validação OCR excedeu o prazo.')),120000);timer.unref();
  child.stdin.on('error',error=>{failure??=error;});child.stdout.on('data',(chunk:Buffer)=>{out+=chunk.toString();if(Buffer.byteLength(out)>65536)stop(new Error('Saída da validação OCR excedeu o limite.'));});
  child.stderr.on('data',(chunk:Buffer)=>{err=(err+chunk.toString()).slice(-2000);});child.on('error',error=>{failure??=error;});
  child.on('close',code=>{clearTimeout(timer);if(killer)clearTimeout(killer);signal?.removeEventListener('abort',onAbort);if(failure)reject(failure);else if(code!==0)reject(new DomainError(422,'OCR_PROOF_INVALID','Prova OCR inválida: '+err.slice(-900)));else accept(out);});
  child.stdin.end(bytes);
 });
 assertOCRGuardRuntime(runtime);signal?.throwIfAborted();
 let result:unknown;try{result=JSON.parse(output);}catch{throw new DomainError(422,'OCR_GUARD_RESULT_INVALID','Resposta da validação OCR inválida.');}
 if(!result||typeof result!=='object'||Array.isArray(result))throw new DomainError(422,'OCR_GUARD_RESULT_INVALID','Resposta da validação OCR inválida.');
 const report=result as Record<string,unknown>,ids=report.checked_item_ids,environment=report.runtime as Record<string,unknown>|undefined;
 if(report.input_sha256!==digest(bytes)||report.source_item_count!==items.length||report.changed_count!==items.filter(row=>row.changed).length||!Array.isArray(ids)||ids.some(x=>typeof x!=='string')||report.checked_count!==ids.length||new Set(ids).size!==ids.length||!environment||typeof environment.python!=='string'||!environment.python||typeof environment.pymupdf!=='string'||!environment.pymupdf)throw new DomainError(422,'OCR_GUARD_RESULT_INVALID','Resposta OCR não corresponde aos itens da transação.');
 return{version:'am-derived-ocr-transaction-v1',raw_artifact_sha256:rawSha256,target_artifact_sha256:targetArtifactSha256??null,base_artifact_sha256:baseArtifactSha256??null,input_sha256:digest(bytes),validator_sha256:runtime,runtime:{python:environment.python,pymupdf:environment.pymupdf},source_item_count:items.length,changed_count:Number(report.changed_count),checked_item_ids:ids as string[]};
}

/** Revalidate the six AM p.176 cells against the exact rows inside a locked
 * publication transaction. A publication without this scoped dataset is a
 * no-op; once either side contains it, all six cells and their pinned raw input
 * must remain present. The caller must hold the publication advisory lock. */
export async function verifyAMOCRPublicationTransition(client:import('pg').PoolClient,basePublication:string|null,targetPublication:string,rawArtifactSha256:string|undefined,signal?:AbortSignal,allowPreviouslyPublishedRollback=false){
 const queryRows=async(publication:string|null)=>publication?(await client.query<{id:string;payload:Record<string,unknown>}>(
  'SELECT id,payload FROM items WHERE publication_id=$1 AND source_id=$2 ORDER BY id',[publication,AM_OCR_SOURCE])).rows:[];
 const [base,target,metadata,baseMetadata]=await Promise.all([queryRows(basePublication),queryRows(targetPublication),client.query<{scope:Record<string,unknown>|null;sha256:string}>("SELECT payload->'update_scope' AS scope,sha256 FROM publications WHERE id=$1",[targetPublication]),basePublication?client.query<{sha256:string}>('SELECT sha256 FROM publications WHERE id=$1',[basePublication]):Promise.resolve({rows:[] as {sha256:string}[]})]);
 const scope=metadata.rows[0]?.scope,baseP176Rows=base.filter(row=>isP176Item(row.payload)),targetP176Rows=target.filter(row=>isP176Item(row.payload));
 const candidateRawSha=scope?.raw_artifact_sha256;
 let rawP176Rows:Record<string,unknown>[]=[],rawSource:Record<string,unknown>|undefined;
 if(Array.isArray(scope?.target_source_ids)&&scope.target_source_ids.includes(AM_OCR_SOURCE)){
  if(typeof candidateRawSha!=='string'||rawArtifactSha256!==candidateRawSha)throw new DomainError(422,'AM_OCR_RAW_BINDING_MISSING','O hash RAW difere do candidato imutável.');
  const raw=await readPinnedRawP176(scope,candidateRawSha);rawP176Rows=raw.items;rawSource=raw.source;
 }
 if(!baseP176Rows.length&&!targetP176Rows.length&&!rawP176Rows.length)return undefined;
 const baseSha=baseMetadata.rows[0]?.sha256;
 if(!allowPreviouslyPublishedRollback){
  if(typeof scope?.base_publication!=='string'||scope.base_publication!==basePublication)throw new DomainError(409,'AM_OCR_BASE_BINDING_MISMATCH','A base efetiva difere ou está ausente no candidato AM.');
  if(typeof scope.base_publication_sha256!=='string'||scope.base_publication_sha256!==baseSha)throw new DomainError(409,'AM_OCR_BASE_HASH_MISMATCH','O hash da base está ausente ou difere do candidato AM.');
 }
 if(allowPreviouslyPublishedRollback&&!targetP176Rows.length)return undefined;
 const expected=[...P176_IDS].sort(),actual=targetP176Rows.map(row=>row.id).sort(),rawIds=rawP176Rows.map(row=>String(row.id)).sort();
 if(actual.length!==expected.length||actual.some((id,index)=>id!==expected[index]))throw new DomainError(422,'AM_OCR_BATCH_INCOMPLETE','A promoção deve preservar o lote completo dos seis objetivos AM p.176.');
 if(targetP176Rows.length&&!baseP176Rows.length&&Array.isArray(scope?.target_source_ids)&&scope.target_source_ids.includes(AM_OCR_SOURCE)&&rawIds.length!==expected.length)throw new DomainError(422,'AM_OCR_RAW_BATCH_INCOMPLETE','A primeira inclusão dos seis objetivos AM p.176 precisa estar no recibo RAW pinado.');
 if(rawP176Rows.length&&(rawIds.length!==expected.length||rawIds.some((id,index)=>id!==expected[index])))throw new DomainError(422,'AM_OCR_RAW_BATCH_INCOMPLETE','O recibo RAW não contém exatamente os seis objetivos AM p.176 revisados.');
 const previous=new Map(baseP176Rows.map(row=>[row.id,row.payload]));
 const previousP176=baseP176Rows.map(row=>row.id).sort();
 if(previousP176.length&& (previousP176.length!==expected.length||previousP176.some((id,index)=>id!==expected[index])))throw new DomainError(409,'AM_OCR_BASE_BATCH_INVALID','A base contém um lote AM p.176 parcial ou inesperado.');
 const sourceResult=await client.query<{payload:Record<string,unknown>}>(
  'SELECT payload FROM sources WHERE publication_id=$1 AND id=$2',[targetPublication,AM_OCR_SOURCE]);
 const source=sourceResult.rows[0]?.payload;
 if(!source)throw new DomainError(422,'AM_OCR_SOURCE_MISSING','A publicação candidata não contém a fonte AM fixada.');
 if(rawSource&&canonical(rawSource)!==canonical(source))throw new DomainError(409,'AM_OCR_RAW_SOURCE_MISMATCH','Metadados da fonte AM diferem do recibo RAW pinado.');
 const rows:TransactionOCRRow[]=targetP176Rows.map(row=>({payload:row.payload,changed:!previous.has(row.id)||canonical(previous.get(row.id))!==canonical(row.payload)}));
 if(rawP176Rows.length){const rawById=new Map(rawP176Rows.map(item=>[String(item.id),item]));for(const row of targetP176Rows)if(canonical(rawById.get(row.id))!==canonical(row.payload))throw new DomainError(409,'AM_OCR_RAW_TARGET_MISMATCH','Itens AM p.176 persistidos diferem do recibo RAW fixado.');}
 const targetP176Ids=new Set(targetP176Rows.map(row=>row.id));
 if(baseP176Rows.some(row=>!targetP176Ids.has(row.id)))throw new DomainError(422,'AM_OCR_BATCH_DELETION','A promoção tenta excluir objetivos AM p.176 revisados.');
 const pinnedRawSha=scope?.raw_artifact_sha256;
 if(typeof pinnedRawSha!=='string'||rawArtifactSha256!==pinnedRawSha)throw new DomainError(422,'AM_OCR_RAW_BINDING_MISSING','A promoção AM precisa do hash RAW fixado no escopo imutável do candidato.');
 const targetSha=metadata.rows[0]?.sha256;
 if(typeof targetSha!=='string'||!/^[a-f0-9]{64}$/.test(targetSha))throw new DomainError(422,'AM_OCR_TARGET_HASH_MISSING','A promoção não tem SHA imutável do artefato alvo.');
 return verifyAMTransactionOCR(source,rows,pinnedRawSha,signal,targetSha,baseSha);
}
