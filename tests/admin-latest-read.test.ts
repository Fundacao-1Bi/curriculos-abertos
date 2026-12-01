import test from 'node:test';
import assert from 'node:assert/strict';
import {createLatestRead} from '../src/app/admin/latest-read';

function deferred<T>() {
 let resolve!:(value:T)=>void,reject!:(reason:Error)=>void;
 const promise=new Promise<T>((ok,fail)=>{resolve=ok;reject=fail;});
 return {promise,resolve,reject};
}

test('inspeção antiga não substitui a consulta mais recente, inclusive após erro',async()=>{
 const latest=createLatestRead(),first=deferred<string>(),second=deferred<string>();
 const seen:string[]=[];
 const one=latest.run(()=>first.promise,value=>seen.push(value),error=>seen.push(`erro ${String(error)}`));
 const two=latest.run(()=>second.promise,value=>seen.push(value),error=>seen.push(`erro ${String(error)}`));
 second.reject(new Error('não encontrado'));await two;
 first.resolve('registro antigo');await one;
 assert.deepEqual(seen,['erro Error: não encontrado']);
});

test('alterar os campos invalida sucesso e falha pendentes',async()=>{
 const latest=createLatestRead(),first=deferred<string>(),second=deferred<string>();
 const seen:string[]=[];
 const one=latest.run(()=>first.promise,value=>seen.push(value),()=>seen.push('erro antigo'));
 latest.invalidate();first.resolve('antigo');await one;
 const two=latest.run(()=>second.promise,value=>seen.push(value),()=>seen.push('erro antigo'));
 latest.invalidate();second.reject(new Error('antigo'));await two;
 await latest.run(async()=> 'novo',value=>seen.push(value),()=>seen.push('erro'));
 assert.deepEqual(seen,['novo']);
});

test('retornar à mesma publicação não aceita resposta anterior à troca',async()=>{
 const latest=createLatestRead(),oldA=deferred<string>(),currentA=deferred<string>();
 const seen:string[]=[];
 const old=latest.run(()=>oldA.promise,value=>seen.push(value),()=>seen.push('erro'));
 latest.invalidate(); // A → B
 latest.invalidate(); // B → A
 const current=latest.run(()=>currentA.promise,value=>seen.push(value),()=>seen.push('erro'));
 oldA.resolve('A antigo');await old;
 currentA.resolve('A atual');await current;
 assert.deepEqual(seen,['A atual']);
});
