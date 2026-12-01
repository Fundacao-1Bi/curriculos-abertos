/** Point-in-time binding of reviewed logical roots to independently inspected
 * QA bind mounts. This is not an inspector, a lock, a writer census, or proof
 * of quiescence. Callers must authenticate the observations under the lease,
 * prevent concurrent mutations, and repeat this check at every boundary. */
import assert from 'node:assert/strict';
import {realpathSync} from 'node:fs';
import {isAbsolute,relative,resolve,sep} from 'node:path';
import {assertReviewedLogicalBundleRoot,type ReviewedLogicalBundleRoot} from '../src/domain/logical-bundle-root';

export type MountObservation={type:string;source:string;destination:string;rw:boolean};
export type ServiceObservation={id:string;project:string;service:string;mounts:MountObservation[]};
export type ReviewedMountBinding={project:string;appId:string;workerId:string;input:ReviewedLogicalBundleRoot;output:ReviewedLogicalBundleRoot};

function overlap(a:string,b:string){const child=(x:string,y:string)=>{const r=relative(x,y);return r===''||(!isAbsolute(r)&&r!=='..'&&!r.startsWith('..'+sep));};return child(a,b)||child(b,a);}

/** No Docker/SQL access is performed. Throws fixed diagnostic on all failures. */
export function verifyMountBinding(workspace:string,pin:ReviewedMountBinding,observed:ServiceObservation[]):void {
 try {
  assert.ok(pin&&typeof pin.project==='string'&&/^curriculos-abertos-clean-[a-z0-9-]+$/.test(pin.project));
  assert.match(pin.appId,/^[a-f0-9]{64}$/);assert.match(pin.workerId,/^[a-f0-9]{64}$/);assert.notEqual(pin.appId,pin.workerId);
  const input=assertReviewedLogicalBundleRoot(workspace,pin.input),output=assertReviewedLogicalBundleRoot(workspace,pin.output);
  assert.ok(!overlap(input,output));
  // Distinct paths may identify the same directory through a mount alias.
  assert.ok(pin.input.device!==pin.output.device||pin.input.inode!==pin.output.inode);
  assert.equal(observed.length,2);assert.equal(new Set(observed.map(x=>x.id)).size,2);
  for(const [service,id] of [['app',pin.appId],['worker',pin.workerId]] as const){
   const matches=observed.filter(x=>x.id===id);assert.equal(matches.length,1);const s=matches[0];
   assert.equal(s.project,pin.project);assert.equal(s.service,service);assert.ok(Array.isArray(s.mounts));
   assert.equal(new Set(s.mounts.map(m=>m.destination)).size,s.mounts.length);
   const target='/app/data/bundles',binding=s.mounts.filter(m=>m.destination===target);assert.equal(binding.length,1);
   assert.equal(binding[0].type,'bind');assert.equal(binding[0].rw,true);
   assert.ok(isAbsolute(binding[0].source));assert.equal(realpathSync(binding[0].source),output);
   for(const mount of s.mounts){
    assert.ok(isAbsolute(mount.destination)&&resolve(mount.destination)===mount.destination);
    if(mount.destination!==target){
     // A nested mount can shadow verified bundle contents in the container.
     assert.ok(!mount.destination.startsWith(target+'/'));
     // A Docker volume can itself be backed by a bind, even when its name does
     // not reveal the host source. A name is not authenticated backing proof.
     // Until that proof exists this intentionally rejects the existing QA's
     // /app/var volume as well; do not interpret success as quiescence.
     assert.notEqual(mount.type,'volume');
     assert.ok(mount.type==='bind'||mount.type==='tmpfs');
     if(mount.type==='bind'){
      assert.ok(isAbsolute(mount.source));const source=realpathSync(mount.source);
      // No alternate mount may alias a writable or input root.
      assert.ok(!overlap(source,output)&&!overlap(source,input));
     }
    }
   }
  }
 } catch { throw Error('QA mount binding could not be verified'); }
}
