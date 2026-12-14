'use client';
import { useId, useRef, useState } from 'react';
import type { Query } from '@/shared/contracts';
import {publicationShareUrl} from '@/shared/share-url';
import {exportRequestJson,pollExport} from '@/shared/export-poll';
import {contributionPayload} from '@/shared/contribution-form';
function selectForCopy(field: HTMLInputElement | HTMLTextAreaElement) {
 // Some browsers finish placing the caret after the focus event.
 requestAnimationFrame(() => {
  if (document.activeElement === field) field.select();
 });
}
export function CopyButton({text,children='Copiar referência'}:{text:string;children?:React.ReactNode}) {const [message,setMessage]=useState('');const [showFallback,setShowFallback]=useState(false);return <><button type="button" className="button secondary" onClick={async()=>{try{await navigator.clipboard.writeText(text);setShowFallback(false);setMessage('Copiado.')}catch{setShowFallback(true);setMessage('Não foi possível copiar. Copie o conteúdo do campo “Texto para copiar”.')}}}>{children}</button><span className="action-message" role="status">{message}</span>{showFallback?<label>Texto para copiar<textarea value={text} readOnly rows={4} onFocus={event=>selectForCopy(event.currentTarget)}/></label>:null}</>;}
export function PrintButton(){return <button type="button" className="button secondary" onClick={()=>window.print()}>Imprimir ou salvar em PDF</button>}
export function ShareButton({publication}:{publication:string}){const [message,setMessage]=useState('');const [fallback,setFallback]=useState('');return <><button type="button" className="button secondary" onClick={async()=>{const address=publicationShareUrl(window.location.href,publication);try{await navigator.clipboard.writeText(address);setFallback('');setMessage('Endereço copiado.')}catch{setFallback(address);setMessage('Não foi possível copiar. Copie o conteúdo do campo “Endereço para compartilhar”.')}}}>Copiar link</button><span role="status" className="action-message">{message}</span>{fallback?<label>Endereço para compartilhar<input value={fallback} readOnly onFocus={event=>selectForCopy(event.currentTarget)}/></label>:null}</>}
function exportInput(query:Query,format:string){const allowed=new Set(['publication','uf','q','stage','component','area','year','age_group','age_months','kind','record_scope','curriculum','edition','relation_type','origin','technical_validation_status','pedagogical_review_status','publication_status','item_id','include_unknown_positions','national_id','source_id','parent_id','period','page','limit','view','ufs','curricula','editions']);const result:Record<string,unknown>={format};for(const [key,value] of Object.entries(query))if(allowed.has(key)&&value!==undefined&&value!=='')result[key]=['include_unknown_positions'].includes(key)?value===true||value==='true':['page','limit'].includes(key)?Number(value):value;return result;}
export function ExportButton({query,format,label}:{query:Query;format:'json'|'csv';label?:string}){
 const button=useRef<HTMLButtonElement>(null);
 const transferFocusFor=useRef('');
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
  const trigger=button.current;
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
     if(target){
      if(trigger && document.activeElement===trigger)transferFocusFor.current=request;
      setLink(target);setStatus(`Arquivo ${format.toUpperCase()} pronto para salvar.`);return;
     }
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
  {currentLink ? <a className="button" href={currentLink} download ref={link=>{
    if(link && transferFocusFor.current===request){transferFocusFor.current='';link.focus();}
  }}>Salvar {format.toUpperCase()}</a> :
   <button className="button" key={request} ref={button} aria-disabled={busy} type="button" onClick={download}>
    {busy ? 'Preparando ' + format.toUpperCase() : currentJobId ? 'Verificar arquivo ' + format.toUpperCase() : label ?? 'Baixar ' + format.toUpperCase()}
   </button>}
  <span role="status">{status}</span>
  {currentJobId && !currentLink && !busy && <a href={'/api/v1/exportacoes/' + encodeURIComponent(currentJobId)}>Detalhes do pedido de {format.toUpperCase()}</a>}
 </div>;
}

export function ContributionForm({recordUrl}: {recordUrl: string}) {
 const prefix = useId();
 const [message, setMessage] = useState('');
 const [busy, setBusy] = useState(false);
 const [done, setDone] = useState(false);
 const [errors, setErrors] = useState<Record<string, string>>({});
 const submission = useRef(false);
 const guidance: Record<string, string> = {
  record_url: 'Use o endereço completo ou um caminho do catálogo que comece com uma barra, como /buscar.',
  description: 'Descreva a mudança em 10 a 5.000 caracteres. Se souber, indique a página do documento.',
  evidence_url: 'Informe um endereço completo que comece com https:// ou http://.',
 };
 function fieldError(field: string) {
  return errors[field] ? <span id={prefix + '-' + field + '-erro'}>{errors[field]}</span> : null;
 }
 function descriptionFor(field: string) {
  const help = prefix + '-' + field + '-ajuda';
  return errors[field] ? help + ' ' + prefix + '-' + field + '-erro' : help;
 }
 return <form className="contribution-form" onInvalid={event => {
  const field = event.target;
  if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
   const message = field.validity.customError ? field.validationMessage :
    field.name === 'description' ? 'Escreva pelo menos 10 caracteres na sugestão.' : 'Confira o formato do endereço.';
   setErrors(previous => ({...previous, [field.name]: message}));
  }
 }} onInput={event => {
  const field = event.target;
  if (field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement) {
   field.setCustomValidity('');
   if (errors[field.name]) setErrors(previous => ({...previous, [field.name]: ''}));
  }
 }} onSubmit={async event => {
  event.preventDefault();
  if (submission.current) return;
  const fields = event.currentTarget.elements;
  const description = fields.namedItem('description') as HTMLTextAreaElement;
  if (description.value.trim().length < 10) {
   description.setCustomValidity('Escreva ao menos 10 caracteres, sem contar os espaços no início e no fim.');
   description.reportValidity();
   return;
  }
  submission.current = true;
  setBusy(true);
  setMessage('Enviando…');
  const form = new FormData(event.currentTarget);
  try {
   const response = await fetch('/api/v1/contribuicoes', {
    method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(contributionPayload(form)),
   });
   if (!response.ok) {
    if (response.status === 429) {
     const minutes = Math.ceil(Number(response.headers.get('Retry-After')) / 60);
     setMessage(minutes > 0 ? `Aguarde ${minutes} ${minutes === 1 ? 'minuto' : 'minutos'} para enviar outra sugestão.` : 'Aguarde alguns minutos antes de enviar outra sugestão.');
    } else {
     setMessage('Não foi possível enviar a sugestão. O texto continua no formulário.');
    }
    submission.current = false;
    return;
   }
   const payload = await response.json();
   const result = payload.data ?? payload;
   const id = result.id ?? result.contribution_id;
   setMessage('A equipe recebeu sua sugestão.' + (id ? ' Guarde o protocolo ' + id + '.' : ''));
   setDone(true);
  } catch {
   submission.current = false;
   setMessage('Não foi possível confirmar o envio. Confira sua conexão. O texto continua no formulário.');
  } finally {
   setBusy(false);
  }
 }}>
  <label>Assunto
   <select name="kind" defaultValue="error" disabled={busy || done}>
    <option value="error">Erro em um registro</option>
    <option value="source">Sugestão de fonte</option>
    <option value="relation">Correspondência entre aprendizagens</option>
   </select>
  </label>
  <div>
   <label htmlFor={prefix + '-pagina'}>Link da página do catálogo (opcional)</label>
   <p className="muted" id={prefix + '-record_url-ajuda'}>{guidance.record_url}</p>
   <input id={prefix + '-pagina'} name="record_url" type="text" inputMode="url" defaultValue={recordUrl} readOnly={busy || done}
    pattern="([Hh][Tt][Tt][Pp][Ss]?://.+|/(?!/).*)" maxLength={1000}
    aria-invalid={errors.record_url ? true : undefined} aria-describedby={descriptionFor('record_url')}/>
   {fieldError('record_url')}
  </div>
  <div>
   <label htmlFor={prefix + '-sugestao'}>Sua sugestão (obrigatória)</label>
   <p className="muted" id={prefix + '-description-ajuda'}>{guidance.description}</p>
   <textarea id={prefix + '-sugestao'} name="description" required minLength={10} maxLength={5000} rows={5} readOnly={busy || done}
    aria-invalid={errors.description ? true : undefined} aria-describedby={descriptionFor('description')}/>
   {fieldError('description')}
  </div>
  <div>
   <label htmlFor={prefix + '-documento'}>Link do documento de referência (opcional)</label>
   <p className="muted" id={prefix + '-evidence_url-ajuda'}>{guidance.evidence_url}</p>
   <input id={prefix + '-documento'} name="evidence_url" type="url" maxLength={2000} pattern="[Hh][Tt][Tt][Pp][Ss]?://.+" readOnly={busy || done}
    aria-invalid={errors.evidence_url ? true : undefined} aria-describedby={descriptionFor('evidence_url')}/>
   {fieldError('evidence_url')}
  </div>
  <label className="honeypot" aria-hidden="true">Deixe vazio<input name="website" tabIndex={-1} autoComplete="off"/></label>
  <p className="muted">Evite incluir nomes de estudantes ou dados pessoais. A equipe revisa as sugestões antes de atualizar o catálogo.</p>
  <button aria-disabled={busy || done} type="submit">{busy ? 'Enviando…' : done ? 'Sugestão enviada' : 'Enviar sugestão'}</button>
  <p role="status">{message}</p>
 </form>;
}
