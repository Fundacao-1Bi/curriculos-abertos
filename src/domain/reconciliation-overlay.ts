import {createHash} from 'node:crypto';
import {lstat,readFile,realpath} from 'node:fs/promises';
import {isAbsolute,relative,resolve,sep} from 'node:path';
import {z} from 'zod';
import {DomainError} from './errors';

const hash=z.string().regex(/^[a-f0-9]{64}$/);
const identifier=z.string().regex(/^[A-Za-z0-9][A-Za-z0-9._-]{0,239}$/);
const manifestSchema=z.object({
 schema:z.literal('curriculos/reconciliation-overlay-v1'),
 root:z.string().min(1).max(1000),
 base_publication:identifier,
 base_artifact_sha256:hash,
 target_source_ids:z.array(identifier).min(1).max(500),
 receipts:z.array(z.object({source_id:identifier,path:z.string().min(1).max(1000),sha256:hash}).strict()).min(1).max(500),
 inheritance:z.string().min(1).max(1000),
 active_reconciliation_modified:z.literal(false)
}).strict();

export interface CandidateReconciliationPin {root:string;manifest_sha256:string;}
export interface VerifiedCandidateReconciliation extends CandidateReconciliationPin {
 base_publication:string;
 base_artifact_sha256:string;
 target_source_ids:string[];
 receipt_sha256:Record<string,string>;
}
const digest=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
function inside(root:string,path:string){const value=relative(root,path);return value!==''&&!value.startsWith('..'+sep)&&value!=='..'&&!isAbsolute(value);}
async function rejectSymlinkPath(root:string,path:string){
 const absolute=resolve(path);
 if(!inside(root,absolute))throw new DomainError(422,'RECONCILIATION_OVERLAY_PATH_INVALID','Overlay de reconciliação precisa ficar dentro do workspace.');
 let current=root;
 for(const part of relative(root,absolute).split(sep)){
  current=resolve(current,part);
  try{if((await lstat(current)).isSymbolicLink())throw new DomainError(422,'RECONCILIATION_OVERLAY_SYMLINK','Overlay de reconciliação não aceita links simbólicos.');}
  catch(error){if(error instanceof DomainError)throw error;if((error as NodeJS.ErrnoException).code==='ENOENT')throw new DomainError(409,'RECONCILIATION_OVERLAY_MISSING','Overlay de reconciliação ou recibo não existe.');throw error;}
 }
}

/**
 * Recheck the exact job-scoped receipt directory before extraction, composition,
 * checker revalidation, or replay. A request pins only the manifest digest; it
 * cannot choose an arbitrary filesystem path.
 */
export async function verifyCandidateReconciliationOverlay(input:{pin:CandidateReconciliationPin;base_publication:string;base_artifact_sha256:string;target_source_ids:string[]}):Promise<VerifiedCandidateReconciliation>{
 const root=resolve(process.cwd());
 const relativeRoot=input.pin.root;
 if(isAbsolute(relativeRoot)||relativeRoot.split(/[\\/]/).includes('..'))throw new DomainError(422,'RECONCILIATION_OVERLAY_PATH_INVALID','Caminho do overlay deve ser relativo e sem travessia.');
 const overlayPath=resolve(root,relativeRoot);
 const fromVar=relative(resolve(root,'var'),overlayPath);
 if(!inside(root,overlayPath)||fromVar==='..'||fromVar.startsWith('..'+sep)||isAbsolute(fromVar))throw new DomainError(422,'RECONCILIATION_OVERLAY_PATH_INVALID','Overlay candidato deve permanecer sob var/.');
 const configured=process.env.CANDIDATE_RECONCILIATION_ROOT;
 if(configured&&resolve(root,configured)!==overlayPath)throw new DomainError(409,'RECONCILIATION_OVERLAY_RUNTIME_MISMATCH','Overlay do job diverge do diretório montado para o runtime.');
 await rejectSymlinkPath(root,overlayPath);
 const actualRoot=await realpath(overlayPath);
 if(actualRoot!==overlayPath)throw new DomainError(422,'RECONCILIATION_OVERLAY_PATH_INVALID','Overlay resolve para outro diretório.');
 const manifestPath=resolve(overlayPath,'manifest.json');await rejectSymlinkPath(root,manifestPath);
 const manifestBytes=await readFile(manifestPath);
 if(digest(manifestBytes)!==input.pin.manifest_sha256)throw new DomainError(409,'RECONCILIATION_OVERLAY_MANIFEST_MISMATCH','Hash do manifesto de overlay diverge do pin do job.');
 let manifest:z.infer<typeof manifestSchema>;
 try{manifest=manifestSchema.parse(JSON.parse(manifestBytes.toString('utf8')));}catch(error){throw new DomainError(422,'RECONCILIATION_OVERLAY_MANIFEST_INVALID',error instanceof Error?error.message:'Manifesto de overlay inválido.');}
 const targets=[...new Set(input.target_source_ids)].sort();
 if(JSON.stringify(targets)!==JSON.stringify(input.target_source_ids.slice().sort())||manifest.root!==relativeRoot||manifest.base_publication!==input.base_publication||manifest.base_artifact_sha256!==input.base_artifact_sha256||JSON.stringify(manifest.target_source_ids)!==JSON.stringify(targets))throw new DomainError(409,'RECONCILIATION_OVERLAY_SCOPE_MISMATCH','Manifesto de overlay diverge da base ou do alvo fixado.');
 const receiptIds=manifest.receipts.map(receipt=>receipt.source_id);
 if(new Set(receiptIds).size!==receiptIds.length||JSON.stringify([...receiptIds].sort())!==JSON.stringify(targets))throw new DomainError(409,'RECONCILIATION_OVERLAY_RECEIPT_SCOPE_MISMATCH','Overlay deve conter exatamente um recibo atual para cada fonte alvo.');
 const receipt_sha256:Record<string,string>={};
 for(const receipt of manifest.receipts){
  if(receipt.path!==`${receipt.source_id}.json`||isAbsolute(receipt.path)||receipt.path.split(/[\\/]/).includes('..'))throw new DomainError(422,'RECONCILIATION_OVERLAY_RECEIPT_PATH_INVALID','Caminho de recibo fora do contrato do overlay.');
  const receiptPath=resolve(overlayPath,receipt.path);await rejectSymlinkPath(root,receiptPath);
  const bytes=await readFile(receiptPath);
  if(digest(bytes)!==receipt.sha256)throw new DomainError(409,'RECONCILIATION_OVERLAY_RECEIPT_HASH_MISMATCH','Checksum do recibo de overlay diverge do manifesto.');
  let value:Record<string,unknown>;
  try{value=JSON.parse(bytes.toString('utf8')) as Record<string,unknown>;}catch{throw new DomainError(422,'RECONCILIATION_OVERLAY_RECEIPT_INVALID','Recibo do overlay não é JSON válido.');}
  if(value.source_id!==receipt.source_id)throw new DomainError(409,'RECONCILIATION_OVERLAY_RECEIPT_SOURCE_MISMATCH','ID da fonte no recibo diverge do manifesto.');
  receipt_sha256[receipt.source_id]=receipt.sha256;
 }
 return{root:relativeRoot,manifest_sha256:input.pin.manifest_sha256,base_publication:manifest.base_publication,base_artifact_sha256:manifest.base_artifact_sha256,target_source_ids:targets,receipt_sha256};
}
