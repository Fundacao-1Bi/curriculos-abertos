'use client';
import { useRef, useState } from 'react';
import type { Query } from '@/shared/contracts';
import {publicationShareUrl} from '@/shared/share-url';
import {exportRequestJson,pollExport} from '@/shared/export-poll';
import {contributionPayload} from '@/shared/contribution-form';
export function CopyButton({text,children='Copiar referência'}:{text:string;children?:React.ReactNode}) {const [message,setMessage]=useState('');const [showFallback,setShowFallback]=useState(false);return <><button type="button" className="button secondary" onClick={async()=>{try{await navigator.clipboard.writeText(text);setShowFallback(false);setMessage('Copiado.')}catch{setShowFallback(true);setMessage('Não foi possível copiar. Selecione o texto abaixo para copiar manualmente.')}}}>{children}</button><span className="action-message" role="status">{message}</span>{showFallback?<textarea aria-label="Texto para copiar" value={text} readOnly rows={4} onFocus={event=>event.currentTarget.select()}/>:null}</>;}
export function PrintButton(){return <button type="button" className="button secondary" onClick={()=>window.print()}>Imprimir relatório / salvar PDF</button>}
export function ShareButton({publication}:{publication:string}){const [message,setMessage]=useState('');const [fallback,setFallback]=useState('');return <><button type="button" className="button secondary" onClick={async()=>{const address=publicationShareUrl(window.location.href,publication);try{await navigator.clipboard.writeText(address);setFallback('');setMessage('Endereço copiado.')}catch{setFallback(address);setMessage('Não foi possível copiar. Selecione o endereço abaixo.')}}}>Compartilhar URL</button><span role="status" className="action-message">{message}</span>{fallback?<input aria-label="Endereço para compartilhar" value={fallback} readOnly onFocus={event=>event.currentTarget.select()}/>:null}</>}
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
  setBusy(true);setStatus(currentJobId?'Consultando exportação…':'Preparando exportação…');setLink('');
  let activeId=currentJobId;
  let postUncertain=false;
  try{
   let result:{id?:string;download_url?:string;url?:string;content?:unknown;status?:string;error?:string;filename?:string}|null=null;
   if(!activeId){
    if(typeof query.publication!=='string'||!query.publication.trim())throw Error('A publicação precisa estar identificada para solicitar a exportação.');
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
     if(target){setLink(target);setStatus('Arquivo pronto para download.');return;}
     if(result.content!==undefined){const blob=new Blob([typeof result.content==='string'?result.content:JSON.stringify(result.content)],{type:format==='csv'?'text/csv;charset=utf-8':'application/json'});const objectUrl=URL.createObjectURL(blob);const a=document.createElement('a');a.href=objectUrl;a.download=result.filename??`curriculos-abertos.${format}`;a.click();setTimeout(()=>URL.revokeObjectURL(objectUrl),5000);setStatus('Download iniciado.');return;}
     if(result.status==='failed'){setStatus(`A exportação ${activeId??''} falhou. Informe este identificador para suporte.`);return;}
     if(result.status==='paused'){setStatus(`A exportação ${activeId??''} está pausada. Consulte o status novamente mais tarde.`);return;}
     if(result.status==='succeeded'){setStatus(`A exportação ${activeId??''} foi concluída sem arquivo disponível. Informe este identificador para suporte.`);return;}
    }
    if(!activeId)throw Error('A exportação não retornou arquivo nem identificador.');
    setStatus('Exportação em processamento. Aguarde…');
    result=await pollExport(activeId,{fetcher:fetch,wait:()=>new Promise(resolve=>setTimeout(resolve,1500)),attempts:120});
    if(!result){setStatus('O processamento continua. Consulte novamente esta exportação.');return;}
   }
  }catch(error){setStatus(postUncertain&&!activeId?'Não foi possível confirmar o pedido; a exportação pode ter sido criada. Repita a solicitação para a mesma publicação.':error instanceof Error?error.message:'Falha temporária na exportação.');}
  finally{inFlight.current.delete(request);setBusy(false);}
 }
 return <div className="export-action"><button className="button" disabled={busy} type="button" onClick={download}>{busy?'Preparando…':currentJobId&&!currentLink?'Consultar exportação':'Baixar '+format.toUpperCase()} <span aria-hidden="true">↓</span></button><span role="status">{status}</span>{currentJobId&&!currentLink?<a href={'/api/v1/exportacoes/'+encodeURIComponent(currentJobId)}>Consultar status da exportação</a>:null}{currentLink?<a className="button secondary" href={currentLink} download>Download {format.toUpperCase()}</a>:null}</div>;
}
export function ContributionForm({recordUrl}:{recordUrl:string}){const [message,setMessage]=useState('');const [busy,setBusy]=useState(false);const [done,setDone]=useState(false);return <form className="contribution-form" onSubmit={async event=>{event.preventDefault();setBusy(true);setMessage('Enviando…');const f=new FormData(event.currentTarget);try{const response=await fetch('/api/v1/contribuicoes',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(contributionPayload(f))});const payload=await response.json();if(!response.ok)throw Error(payload.error?.message??payload.message??'Não foi possível enviar.');const result=payload.data??payload;setMessage('Contribuição recebida. Acompanhamento: '+String(result.id??result.contribution_id??'registrado')+'. Ela será analisada antes de qualquer alteração pública.');setDone(true);}catch(error){setMessage(error instanceof Error?error.message:'Falha temporária. Tente novamente.');}finally{setBusy(false);}}}><label>Tipo de contribuição<select name="kind" defaultValue="error"><option value="error">Erro em um registro</option><option value="source">Sugestão de fonte</option><option value="relation">Correspondência entre aprendizagens</option></select></label><label>Registro ou página afetada<input name="record_url" type="text" defaultValue={recordUrl} placeholder="URL da aprendizagem ou caminho /aprendizagens/…" maxLength={1000}/></label><label>O que precisa ser corrigido?<textarea name="description" required minLength={10} maxLength={5000} rows={7} placeholder="Descreva o erro, sugira uma fonte ou explique a contestação."/></label><label>Link da evidência (opcional)<input name="evidence_url" type="url" maxLength={2000} placeholder="https://…"/></label><label className="honeypot" aria-hidden="true">Deixe vazio<input name="website" tabIndex={-1} autoComplete="off"/></label><p className="muted">Não inclua dados de estudantes, contatos pessoais ou informações privadas. Não é necessário criar conta.</p><button disabled={busy||done} type="submit">{busy?'Enviando…':done?'Contribuição registrada':'Enviar contribuição ↗'}</button><p role="status" className="notice">{message||'A contribuição entra em uma fila de revisão e não altera os dados publicados.'}</p></form>}
