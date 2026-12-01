'use client';
import { useRef, useState } from 'react';
import type { Query } from '@/shared/contracts';
import {publicationShareUrl} from '@/shared/share-url';
import {exportRequestJson,pollExport} from '@/shared/export-poll';
import {contributionPayload} from '@/shared/contribution-form';
export function CopyButton({text,children='Copiar referência'}:{text:string;children?:React.ReactNode}) {const [message,setMessage]=useState('');const [showFallback,setShowFallback]=useState(false);return <><button type="button" className="button secondary" onClick={async()=>{try{await navigator.clipboard.writeText(text);setShowFallback(false);setMessage('Copiado.')}catch{setShowFallback(true);setMessage('Não foi possível copiar. Selecione o texto abaixo para copiar manualmente.')}}}>{children}</button><span className="action-message" role="status">{message}</span>{showFallback?<textarea aria-label="Texto para copiar" value={text} readOnly rows={4} onFocus={event=>event.currentTarget.select()}/>:null}</>;}
export function PrintButton(){return <button type="button" className="button secondary" onClick={()=>window.print()}>Imprimir ou salvar em PDF</button>}
export function ShareButton({publication}:{publication:string}){const [message,setMessage]=useState('');const [fallback,setFallback]=useState('');return <><button type="button" className="button secondary" onClick={async()=>{const address=publicationShareUrl(window.location.href,publication);try{await navigator.clipboard.writeText(address);setFallback('');setMessage('Endereço copiado.')}catch{setFallback(address);setMessage('Não foi possível copiar. Selecione o endereço abaixo.')}}}>Copiar link</button><span role="status" className="action-message">{message}</span>{fallback?<input aria-label="Endereço para compartilhar" value={fallback} readOnly onFocus={event=>event.currentTarget.select()}/>:null}</>}
function exportInput(query:Query,format:string){const allowed=new Set(['publication','uf','q','stage','component','area','year','age_group','age_months','kind','curriculum','edition','relation_type','origin','technical_validation_status','pedagogical_review_status','publication_status','item_id','include_unknown_positions','national_id','source_id','parent_id','period','page','limit','view','ufs','curricula','editions']);const result:Record<string,unknown>={format};for(const [key,value] of Object.entries(query))if(allowed.has(key)&&value!==undefined&&value!=='')result[key]=['include_unknown_positions'].includes(key)?value===true||value==='true':['page','limit'].includes(key)?Number(value):value;return result;}
export function ExportButton({query,format}:{query:Query;format:'json'|'csv'}){
 const inFlight=useRef(new Set<string>());
 const [messages,setMessages]=useState<Record<string,string>>({});const [pending,setPending]=useState<Record<string,boolean>>({});
 const [links,setLinks]=useState<Record<string,string>>({});const [jobs,setJobs]=useState<Record<string,string>>({});
 const request=JSON.stringify(exportInput(query,format));
 const currentJobId=jobs[request];const currentLink=links[request]??'';const status=messages[request]??'';const busy=pending[request]??false;
 const setStatus=(text:string)=>setMessages(previous=>({...previous,[request]:text}));
 const setBusy=(value:boolean)=>setPending(previous=>({...previous,[request]:value}));
 const setLink=(value:string)=>setLinks(previous=>({...previous,[request]:value}));
 async function download(){
  if(inFlight.current.has(request))return;
  inFlight.current.add(request);
  setBusy(true);setStatus(currentJobId?'Verificando arquivo…':'Preparando arquivo…');setLink('');
  let activeId=currentJobId;
  let postUncertain=false;
  try{
   let result:{id?:string;download_url?:string;url?:string;content?:unknown;status?:string;error?:string;filename?:string}|null=null;
   if(!activeId){
    if(typeof query.publication!=='string'||!query.publication.trim())throw Error('Escolha uma edição para baixar os dados.');
    postUncertain=true;
    const {response,payload:json}=await exportRequestJson(fetch,'/api/v1/exportacoes',{method:'POST',headers:{'content-type':'application/json'},body:request});
    postUncertain=response.status>=500;
    if(!response.ok)throw Error(json.error?.message??json.message??'Não foi possível exportar.');
    result=json.data??json;
    if(typeof result?.id==='string'&&/^[a-zA-Z0-9_-]{1,100}$/.test(result.id)){activeId=result.id;setJobs(previous=>({...previous,[request]:activeId!}));}
    postUncertain=!(activeId||result?.download_url||result?.url||result?.content!==undefined);
    if(postUncertain)throw Error('A exportação não retornou arquivo nem identificador.');
   }
   for(;;){
    if(result){
     const target=result.download_url??result.url;
     if(target){setLink(target);setStatus('Arquivo pronto.');return;}
     if(result.content!==undefined){const blob=new Blob([typeof result.content==='string'?result.content:JSON.stringify(result.content)],{type:format==='csv'?'text/csv;charset=utf-8':'application/json'});const objectUrl=URL.createObjectURL(blob);const a=document.createElement('a');a.href=objectUrl;a.download=result.filename??`curriculos-abertos.${format}`;a.click();setTimeout(()=>URL.revokeObjectURL(objectUrl),5000);setStatus('Download iniciado.');return;}
     if(result.status==='failed'){setStatus(`A exportação ${activeId??''} falhou. Informe este identificador para suporte.`);return;}
     if(result.status==='paused'){setStatus(`A exportação ${activeId??''} está pausada. Consulte o status novamente mais tarde.`);return;}
     if(result.status==='succeeded'){setStatus(`A exportação ${activeId??''} foi concluída sem arquivo disponível. Informe este identificador para suporte.`);return;}
    }
    if(!activeId)throw Error('A exportação não retornou arquivo nem identificador.');
    setStatus('Preparando o arquivo. Isso pode levar alguns minutos.');
    result=await pollExport(activeId,{fetcher:fetch,wait:()=>new Promise(resolve=>setTimeout(resolve,1500)),attempts:120});
    if(!result){setStatus('O arquivo ainda está em preparo. Você pode verificar novamente.');return;}
   }
  }catch(error){setStatus(postUncertain&&!activeId?'Não foi possível confirmar o pedido. Tente novamente com a mesma edição.':error instanceof Error?error.message:'Falha temporária na exportação.');}
  finally{inFlight.current.delete(request);setBusy(false);}
 }
 return <div className="export-action">
  {currentLink ? <a className="button" href={currentLink} download>Salvar {format.toUpperCase()}</a> :
   <button className="button" disabled={busy} type="button" onClick={download}>
    {busy ? 'Preparando…' : currentJobId ? 'Verificar arquivo' : 'Baixar ' + format.toUpperCase()}
   </button>}
  <span role="status">{status}</span>
  {currentJobId && !currentLink && !busy && <a href={'/api/v1/exportacoes/' + encodeURIComponent(currentJobId)}>Detalhes do pedido</a>}
 </div>;
}

export function ContributionForm({recordUrl}: {recordUrl: string}) {
 const [message, setMessage] = useState('');
 const [busy, setBusy] = useState(false);
 const [done, setDone] = useState(false);
 return <form className="contribution-form" onSubmit={async event => {
  event.preventDefault();
  setBusy(true);
  setMessage('Enviando…');
  const form = new FormData(event.currentTarget);
  try {
   const response = await fetch('/api/v1/contribuicoes', {
    method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(contributionPayload(form)),
   });
   const payload = await response.json();
   if (!response.ok) throw Error(payload.error?.message ?? payload.message ?? 'Não foi possível enviar a sugestão.');
   const result = payload.data ?? payload;
   const id = result.id ?? result.contribution_id;
   setMessage('A equipe recebeu sua sugestão.' + (id ? ' Guarde o protocolo ' + id + '.' : ''));
   setDone(true);
  } catch (error) {
   setMessage(error instanceof Error ? error.message : 'Falha ao enviar. Tente novamente.');
  } finally {
   setBusy(false);
  }
 }}>
  <label>Assunto
   <select name="kind" defaultValue="error">
    <option value="error">Erro em um registro</option>
    <option value="source">Sugestão de fonte</option>
    <option value="relation">Correspondência entre aprendizagens</option>
   </select>
  </label>
  <label>Link da página do catálogo (opcional)
   <input name="record_url" type="text" defaultValue={recordUrl} placeholder="Cole o endereço da página" maxLength={1000}/>
  </label>
  <label>Sua sugestão
   <textarea name="description" required minLength={10} maxLength={5000} rows={5} placeholder="Indique a mudança e, se souber, a página do documento."/>
  </label>
  <label>Link do documento de referência (opcional)
   <input name="evidence_url" type="url" maxLength={2000} placeholder="https://…"/>
  </label>
  <label className="honeypot" aria-hidden="true">Deixe vazio<input name="website" tabIndex={-1} autoComplete="off"/></label>
  <p className="muted">Evite incluir nomes de estudantes ou dados pessoais. A equipe revisa as sugestões antes de atualizar o catálogo.</p>
  <button disabled={busy || done} type="submit">{busy ? 'Enviando…' : done ? 'Sugestão enviada' : 'Enviar sugestão'}</button>
  <p role="status">{message}</p>
 </form>;
}
