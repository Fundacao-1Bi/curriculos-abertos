import {UFS} from '../shared/contracts';

const hash=(value:unknown):value is string=>typeof value==='string'&&/^[a-f0-9]{64}$/.test(value);
const object=(value:unknown):Record<string,unknown>|undefined=>value&&typeof value==='object'&&!Array.isArray(value)?value as Record<string,unknown>:undefined;
const text=(value:unknown):value is string=>typeof value==='string'&&value.length>0;
const stable=(value:unknown):string=>Array.isArray(value)?'['+value.map(stable).join(',')+']':value&&typeof value==='object'?'{'+Object.entries(value as Record<string,unknown>).sort(([a],[b])=>a.localeCompare(b)).map(([key,item])=>JSON.stringify(key)+':'+stable(item)).join(',')+'}':JSON.stringify(value)??'null';

export interface PreparedCandidateEvidence {
 publication:string;
 base_publication:string;
 base_sha256:string;
 raw_publication:string;
 raw_sha256:string;
 target_source_ids:string[];
 manifest_path:string;
 artifact_sha256:string;
 checker_path:string;
 checker_report_sha256:string;
 checker_input_bundle_sha256:string;
 item_count:number;
 source_count:number;
 relation_count:number;
 scope_count:number;
 overlay_root:string;
 overlay_manifest_sha256:string;
 overlay_receipt_sha256:Record<string,string>;
}

/** A RAW source artifact may remain filesystem-only; if persisted, its two artifact pins must agree. */
export function rawArtifactPublicationMatches(row:{sha256?:unknown;artifact_manifest_sha256?:unknown}|undefined,expectedSha256:string){
 return Boolean(row&&row.sha256===expectedSha256&&row.artifact_manifest_sha256===expectedSha256);
}

/** A scoped RAW artifact contains its targets plus the pinned national context copied unchanged from the base. */
export function assertPreparedRawSourceUpdateManifest(rawValue:unknown,baseValue:unknown,candidateValue:unknown,pin:Pick<PreparedCandidateEvidence,'raw_publication'|'base_publication'|'base_sha256'|'target_source_ids'>){
 const raw=object(rawValue),base=object(baseValue),candidate=object(candidateValue);
 if(!raw||!base||!candidate||raw.id!==pin.raw_publication||raw.publication_kind!=='source_update_receipt'||raw.base_publication!==pin.base_publication||raw.context_publication!==pin.base_publication||raw.base_artifact_sha256!==pin.base_sha256||raw.base_publication_sha256!==pin.base_sha256||base.id!==pin.base_publication)throw new Error('RAW não está vinculado à publicação base e ao recibo de atualização fixados.');
 const sourceMap=(value:Record<string,unknown>,label:string)=>{
  if(!Array.isArray(value.sources))throw new Error(`${label} não contém inventário de fontes.`);
  const map=new Map<string,Record<string,unknown>>();
  for(const entry of value.sources){const source=object(entry),id=source?.id;if(!text(id)||map.has(id))throw new Error(`${label} contém fonte sem ID ou com ID repetido.`);map.set(id,source!);}
  return map;
 };
 const ids=(value:unknown,label:string)=>{
  if(!Array.isArray(value)||value.some(id=>!text(id)))throw new Error(`${label} não contém IDs válidos.`);
  const result=[...value as string[]].sort();if(new Set(result).size!==result.length)throw new Error(`${label} contém IDs repetidos.`);return result;
 };
 const rawSources=sourceMap(raw,'RAW'),baseSources=sourceMap(base,'Base'),candidateSources=sourceMap(candidate,'Candidato');
 const targets=ids(raw.target_source_ids,'Alvos declarados no RAW'),expectedTargets=[...pin.target_source_ids].sort();
 if(stable(targets)!==stable(expectedTargets))throw new Error('Alvos declarados no RAW divergem do conjunto pinado.');
 const contextIds=ids(raw.context_source_ids,'Contexto declarado no RAW'),expectedContext=[...baseSources.values()].filter(source=>source.uf==='BR').map(source=>String(source.id)).sort();
 if(stable(contextIds)!==stable(expectedContext))throw new Error('Contexto nacional do RAW diverge do inventário da base pinada.');
 const expectedSourceIds=[...targets,...contextIds].sort(),actualSourceIds=[...rawSources.keys()].sort();
 if(stable(actualSourceIds)!==stable(expectedSourceIds))throw new Error('Inventário de fontes RAW não é exatamente alvo mais contexto.');
 for(const id of contextIds){const supplied=rawSources.get(id),pinned=baseSources.get(id);if(!pinned||!supplied||stable(supplied)!==stable(pinned))throw new Error(`Fonte de contexto ${id} diverge da base imutável.`);}
 for(const id of targets){const supplied=rawSources.get(id),candidateSource=candidateSources.get(id);if(!supplied||!candidateSource||stable(supplied)!==stable(candidateSource))throw new Error(`Fonte alvo ${id} diverge entre o RAW e o candidato.`);}
 return{target_source_ids:targets,context_source_ids:contextIds};
}

/** Validate the closeout's claim shape before independently checking every pin. */
export function parsePreparedCandidateEvidence(value:unknown,publicationId:string):PreparedCandidateEvidence {
 const root=object(value),base=object(root?.base),raw=object(root?.raw_receipt),candidate=object(root?.candidate),sp=object(root?.sp),national=object(root?.national_gate),preservation=object(root?.global_preservation),overlay=object(preservation?.reconciliation_overlay);
 const targets=raw?.target_source_ids,otherUfs=national?.unrelated_pending_ufs,receiptHashes=overlay?.receipt_sha256;
 if(root?.schema_version!==1||root?.actor_type!=='automated'||root?.acceptance_scope!=='ACE-01/SP private source-update composition')throw new Error('Recibo preparado não declara o escopo automatizado ACE-01/SP esperado.');
 if(!base||!text(base.publication)||!hash(base.sha256)||base.default_before!==base.publication||!raw||!text(raw.publication)||!hash(raw.sha256)||!Array.isArray(targets)||targets.length===0||targets.some(id=>!text(id)))throw new Error('Recibo preparado não fixa base, recibo RAW e fontes alvo.');
 const normalizedTargets=[...targets as string[]].sort();if(new Set(normalizedTargets).size!==normalizedTargets.length)throw new Error('Recibo preparado contém fontes alvo repetidas.');
 if(!candidate||candidate.publication!==publicationId||candidate.visibility!=='prepared'||candidate.default_after!==base.publication||!text(candidate.manifest_path)||!hash(candidate.artifact_sha256)||!text(candidate.checker_path)||!hash(candidate.checker_report_sha256)||!hash(candidate.checker_input_bundle_sha256)||![candidate.item_count,candidate.source_count,candidate.relation_count].every(n=>Number.isSafeInteger(n)&&Number(n)>=0)||Number(candidate.item_count)<1||Number(candidate.source_count)<1)throw new Error('Recibo preparado não fixa o candidato, manifesto, checker e contagens esperados.');
 if(!sp||sp.coverage_ready!==true||!Number.isSafeInteger(sp.scope_count)||Number(sp.scope_count)<1||sp.ready_scopes!==sp.scope_count)throw new Error('Recibo preparado não declara cobertura SP completa.');
 const expectedOtherUfs=Object.keys(UFS).filter(uf=>uf!=='SP').sort();
 if(!national||national.passed!==false||!Array.isArray(otherUfs)||JSON.stringify([...otherUfs].sort())!==JSON.stringify(expectedOtherUfs)||otherUfs.some(uf=>!text(uf)))throw new Error('Recibo preparado deve conservar o gate nacional fechado e suas UFs pendentes.');
 if(!preservation||preservation.mode!=='base-plus-source-update'||preservation.base_publication!==base.publication||preservation.candidate_publication!==publicationId||!Array.isArray(preservation.target_source_ids)||JSON.stringify([...preservation.target_source_ids].sort())!==JSON.stringify(normalizedTargets))throw new Error('Prova de preservação declarada diverge da base, candidato ou fontes alvo.');
 if(!overlay||!text(overlay.root)||!hash(overlay.manifest_sha256)||!receiptHashes||typeof receiptHashes!=='object'||Array.isArray(receiptHashes))throw new Error('Overlay pinado ausente no recibo preparado.');
 const receiptMap=receiptHashes as Record<string,unknown>;if(JSON.stringify(Object.keys(receiptMap).sort())!==JSON.stringify(normalizedTargets)||Object.values(receiptMap).some(digest=>!hash(digest)))throw new Error('Recibos do overlay não correspondem exatamente às fontes alvo.');
 if(!hash(root.overlay_manifest_sha256)||root.overlay_manifest_sha256!==overlay.manifest_sha256)throw new Error('Hash do overlay diverge entre as provas independentes do recibo.');
 return{publication:publicationId,base_publication:String(base.publication),base_sha256:String(base.sha256),raw_publication:String(raw.publication),raw_sha256:String(raw.sha256),target_source_ids:normalizedTargets,manifest_path:String(candidate.manifest_path),artifact_sha256:String(candidate.artifact_sha256),checker_path:String(candidate.checker_path),checker_report_sha256:String(candidate.checker_report_sha256),checker_input_bundle_sha256:String(candidate.checker_input_bundle_sha256),item_count:Number(candidate.item_count),source_count:Number(candidate.source_count),relation_count:Number(candidate.relation_count),scope_count:Number(sp.scope_count),overlay_root:String(overlay.root),overlay_manifest_sha256:String(overlay.manifest_sha256),overlay_receipt_sha256:Object.fromEntries(Object.entries(receiptMap).map(([key,digest])=>[key,String(digest)]))};
}
