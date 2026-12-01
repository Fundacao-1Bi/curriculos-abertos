import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,realpathSync,rmSync,lstatSync,symlinkSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {verifyMountBinding,type MountObservation,type ReviewedMountBinding,type ServiceObservation} from '../scripts/qa-runtime-mount-binding';

test('binds both reviewed service identities and rejects shadowing, aliasing and root drift',()=>{
 const work=realpathSync(mkdtempSync(join(tmpdir(),'qa-mount-binding-')));
 try{
  const input=join(work,'input'),output=join(work,'output'),other=join(work,'other');for(const p of [input,output,other])mkdirSync(p);
  const pinDir=(path:string)=>{const s=lstatSync(path,{bigint:true});return {path,device:String(s.dev),inode:String(s.ino)};};
  const pin:ReviewedMountBinding={project:'curriculos-abertos-clean-example',appId:'a'.repeat(64),workerId:'b'.repeat(64),input:pinDir(input),output:pinDir(output)};
  const mounts:MountObservation[]=[{type:'bind',source:output,destination:'/app/data/bundles',rw:true},{type:'bind',source:other,destination:'/app/data',rw:false}];
  const services:ServiceObservation[]=[{id:pin.appId,project:pin.project,service:'app',mounts:structuredClone(mounts)},{id:pin.workerId,project:pin.project,service:'worker',mounts:structuredClone(mounts)}];
  verifyMountBinding(work,pin,services);
  const bad=(modify:(p:ReviewedMountBinding,s:ServiceObservation[])=>void)=>{const p=structuredClone(pin),s=structuredClone(services);modify(p,s);assert.throws(()=>verifyMountBinding(work,p,s),/^Error: QA mount binding could not be verified$/);};
  bad((_,s)=>{s[1].id=s[0].id;});
  bad((_,s)=>{s[0].project='other';});
  bad((_,s)=>{s[0].mounts[0].rw=false;});
  bad((_,s)=>{s[0].mounts[0].source=other;});
  bad((_,s)=>{s[0].mounts.push({type:'volume',source:'opaque',destination:'/app/data/bundles/shadow',rw:true});});
  bad((_,s)=>{s[0].mounts.push({type:'volume',source:'opaque',destination:'/app/var',rw:true});});
  bad((_,s)=>{s[0].mounts.push({type:'bind',source:output,destination:'/elsewhere',rw:true});});
  bad((p)=>{p.input=p.output;});
  bad((p)=>{p.output.inode='0';});
  const nested=join(output,'nested');mkdirSync(nested);bad((p)=>{p.input=pinDir(nested);});
  const alias=join(work,'alias');symlinkSync(output,alias);bad((p)=>{p.output.path=alias;});
 }finally{rmSync(work,{recursive:true,force:true});}
});
