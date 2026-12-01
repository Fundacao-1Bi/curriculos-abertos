export class ExportRequestTimeout extends Error {
 constructor(){super('A consulta demorou demais. Tente consultar novamente.');this.name='ExportRequestTimeout';}
}

/** Bound both the HTTP request and response parsing; aborting does not cancel server-side work. */
export async function exportRequestJson(fetcher:typeof fetch,url:string,init:RequestInit={},timeoutMs=30000){
 const controller=new AbortController();
 let timer:ReturnType<typeof setTimeout>|undefined;
 try{
  return await Promise.race([
   (async()=>{const response=await fetcher(url,{...init,signal:controller.signal});return {response,payload:await response.json()};})(),
   new Promise<never>((_,reject)=>{timer=setTimeout(()=>{reject(new ExportRequestTimeout());controller.abort();},timeoutMs);}),
  ]);
 }finally{if(timer!==undefined)clearTimeout(timer);}
}

/** Poll an existing export without creating another job. */
export async function pollExport(id:string,options:{fetcher:typeof fetch;wait:()=>Promise<void>;attempts:number}){
 for(let i=0;i<options.attempts;i++){
  const {response,payload}=await exportRequestJson(options.fetcher,'/api/v1/exportacoes/'+encodeURIComponent(id));
  if(!response.ok)throw Error(payload.error?.message??payload.message??'Erro ao acompanhar exportação.');
  const result=payload.data??payload;
  if(result.id!==id)throw Error('A resposta não corresponde à exportação solicitada.');
  if(result.download_url||result.url||result.content!==undefined||['failed','paused','succeeded'].includes(result.status))return result;
  if(i+1<options.attempts)await options.wait();
 }
 return null;
}
