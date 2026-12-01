/** Detect changes to reviewed transport code and its installed JS dependencies.
 * This is a drift check, not a trusted bootstrap: imports execute before it. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {lstatSync,readdirSync,readFileSync,realpathSync} from 'node:fs';
import {join,relative} from 'node:path';
import {sourceTreeHash} from './release-check';

export const BARRIER_DEPENDENCIES=['tsx','esbuild',`@esbuild/${process.platform}-${process.arch}`,'pg','pg-pool','pg-protocol','pg-types','pg-connection-string','pgpass','pg-cloudflare','postgres-array','postgres-bytea','postgres-date','postgres-interval','split2','xtend','pg-int8'];
export function barrierDependencyHash(root:string){
 const h=createHash('sha256');
 const walk=(path:string)=>{const st=lstatSync(path);assert.ok(!st.isSymbolicLink(),'Symlinked transport dependency refused');
  if(st.isDirectory())for(const name of readdirSync(path).sort())walk(join(path,name));
  else {assert.ok(st.isFile(),'Non-file transport dependency refused');h.update(relative(root,path)).update('\0').update(readFileSync(path)).update('\0');}};
 for(const name of BARRIER_DEPENDENCIES)walk(join(root,'node_modules',name));return h.digest('hex');
}
export function nodeExecutableIdentity(){const path=realpathSync(process.execPath);return {path,sha256:createHash('sha256').update(readFileSync(path)).digest('hex')};}
export function assertBarrierCodeIdentity(root:string,sourceHash:string,dependencyHash:string,nodePath:string,nodeHash:string){
 assert.match(sourceHash,/^[a-f0-9]{64}$/);assert.match(dependencyHash,/^[a-f0-9]{64}$/);
 assert.deepEqual(nodeExecutableIdentity(),{path:nodePath,sha256:nodeHash},'Reviewed Node executable changed before barrier SQL');
 assert.equal(sourceTreeHash(root),sourceHash,'Reviewed source changed before barrier SQL');
 assert.equal(barrierDependencyHash(root),dependencyHash,'Reviewed transport dependencies changed before barrier SQL');
}
