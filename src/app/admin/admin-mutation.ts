/** A request may have committed even when no trustworthy response arrives. */
export class AdminMutationUncertain extends Error {
 constructor(){super('Não foi possível confirmar a operação. Atualize a consulta antes de tentar novamente.');this.name='AdminMutationUncertain';}
}

/** Preserve a confirmed write even when the follow-up read is unavailable. */
export async function adminMutation<T>(
 path:string,
 body:unknown,
 refresh:()=>Promise<void>,
 fetcher:typeof fetch=fetch,
):Promise<{data:T;refreshFailed:boolean}>{
 let response:Response;
 try{response=await fetcher(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});}
 catch{throw new AdminMutationUncertain();}
 // A timeout or server failure may occur after a commit; do not invite a blind retry.
 if(response.status===408||response.status>=500)throw new AdminMutationUncertain();
 let json;
 try{json=await response.json();}
 catch{if(response.ok)throw new AdminMutationUncertain();throw new Error('Operação recusada; não foi possível ler os detalhes.');}
 if(!response.ok)throw new Error(json?.error?.message || 'Operação não concluída.');
 if(!json||typeof json!=='object'||Array.isArray(json)||!Object.hasOwn(json,'data'))throw new AdminMutationUncertain();
 try{await refresh();return {data:json.data as T,refreshFailed:false};}
 catch{return {data:json.data as T,refreshFailed:true};}
}
