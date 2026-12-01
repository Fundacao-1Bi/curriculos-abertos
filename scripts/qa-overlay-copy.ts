import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readFileSync,readdirSync,realpathSync} from 'node:fs';
import {basename,dirname,isAbsolute,relative,resolve,sep} from 'node:path';

type OverlayMount={Destination:string;Source:string;RW:boolean};
type ReceiptManifest={root:string;receipts:{path:string;sha256:string}[]};
const digest=(value:string|Buffer)=>createHash('sha256').update(value).digest('hex');
const hostPath=(value:string)=>resolve(value.replace(/^\/host_mnt(?=\/)/,''));
const inside=(root:string,path:string)=>{const rel=relative(root,path);return rel!==''&&rel!=='..'&&!rel.startsWith('..'+sep)&&!isAbsolute(rel);};

/** Verify the pinned overlay mount, including a read-only run-owned copy retained by an earlier ACE QA. */
export function verifyQaReceiptOverlayMount(input:{mount:OverlayMount|undefined;root:string;expectedSource:string;expectedManifestSha256:string;expectedProject:string;expectedContainerIds:string[]}):{present:boolean;source:string|null;read_only:boolean|null;reused_copy:boolean;verified_copy_run_id?:string}{
 const {mount}=input;if(!mount)return{present:false,source:null,read_only:null,reused_copy:false};
 assert.equal(mount.Destination,'/app/var/candidate-reconciliation');assert.equal(mount.RW,false,'Retained reconciliation receipt overlay must be read-only.');
 const root=realpathSync(resolve(input.root)),expectedSource=resolve(root,input.expectedSource),source=hostPath(mount.Source),expectedManifestPath=resolve(expectedSource,'manifest.json');
 assert.equal(realpathSync(expectedSource),expectedSource,'Pinned reconciliation overlay source cannot be a symlink.');
 const manifestBytes=readFileSync(expectedManifestPath);assert.equal(digest(manifestBytes),input.expectedManifestSha256,'Pinned reconciliation overlay manifest changed.');
 const manifest=JSON.parse(manifestBytes.toString('utf8')) as ReceiptManifest;assert.equal(manifest.root,'var/candidate-reconciliation');assert.ok(Array.isArray(manifest.receipts)&&manifest.receipts.length>0);
 if(source===expectedSource){
  for(const receipt of manifest.receipts){assert.ok(receipt.path&&!receipt.path.split(/[\\/]/).includes('..'));const path=resolve(expectedSource,receipt.path);assert.ok(inside(expectedSource,path));assert.equal(digest(readFileSync(path)),receipt.sha256);}
  return{present:true,source,read_only:true,reused_copy:false};
 }
 const jobsRoot=resolve(root,'var/jobs');assert.ok(inside(jobsRoot,source),'Alternate overlay source must be a run-owned directory under var/jobs.');assert.equal(basename(source),'candidate-reconciliation');assert.equal(realpathSync(source),source,'Retained overlay copy cannot be a symlink.');
 const runRoot=dirname(source),runId=basename(runRoot),recordPath=resolve(runRoot,'retention.json');assert.ok(inside(jobsRoot,recordPath));
 const record=JSON.parse(readFileSync(recordPath,'utf8')) as {id:string;kind:string;status:string;root:string;inputs:Record<string,unknown>;resources:{kind:string;id:string;path?:string;owned:boolean;status:string;metadata?:Record<string,unknown>}[];retention?:{resource_use_snapshot?:{path?:string;bind_mounts?:{container_id:string;source:string;destination:string}[]}[]}};
 assert.equal(record.id,runId);assert.equal(record.kind,'sp-acceptance');assert.equal(record.status,'retained');assert.equal(resolve(record.root),root);assert.equal(record.inputs.project,input.expectedProject);assert.equal(record.inputs.overlay_sha256,input.expectedManifestSha256);
 const resource=record.resources.find(item=>item.kind==='directory'&&resolve(item.path??'')===source);assert(resource&&resource.owned&&resource.status==='created');assert.equal(resource.metadata?.manifest_sha256,input.expectedManifestSha256);
 const usage=record.retention?.resource_use_snapshot?.find(item=>resolve(item.path??'')===source);assert(usage,'Retained overlay copy lacks a current resource-use snapshot.');
 const boundContainers=(usage.bind_mounts??[]).filter(item=>item.destination==='/app/var/candidate-reconciliation'&&hostPath(item.source)===source).map(item=>item.container_id).sort();
 assert.deepEqual(boundContainers,[...input.expectedContainerIds].sort(),'Retained overlay copy is not mounted by the exact current app and worker.');
 const receiptNames=['manifest.json'];
 for(const receipt of manifest.receipts){assert.ok(typeof receipt.path==='string'&&receipt.path&&!receipt.path.split(/[\\/]/).includes('..'));const reference=resolve(expectedSource,receipt.path),copy=resolve(source,receipt.path);assert.ok(inside(expectedSource,reference)&&inside(source,copy));assert.equal(lstatSync(reference).isFile(),true);assert.equal(lstatSync(copy).isFile(),true);const expected=readFileSync(reference),actual=readFileSync(copy);assert.equal(digest(expected),receipt.sha256);assert.equal(digest(actual),receipt.sha256);assert.ok(expected.equals(actual),`Retained overlay receipt differs from the pinned source: ${receipt.path}`);receiptNames.push(receipt.path);}
 const closeoutName='ca-632-private-composition-closeout-v6.json',closeoutHash=record.inputs.closeout_sha256;assert.match(String(closeoutHash),/^[a-f0-9]{64}$/);const closeout=resolve(source,closeoutName);assert.equal(lstatSync(closeout).isFile(),true);assert.equal(digest(readFileSync(closeout)),closeoutHash);
 receiptNames.push(closeoutName);assert.deepEqual(readdirSync(source).sort(),receiptNames.sort(),'Retained overlay copy has missing or unexpected files.');
 return{present:true,source,read_only:true,reused_copy:true,verified_copy_run_id:runId};
}
