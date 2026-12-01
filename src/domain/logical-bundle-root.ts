import {lstatSync,realpathSync} from 'node:fs';
import {isAbsolute,relative,resolve,sep} from 'node:path';
import {DomainError} from './errors';

/** Identity supplied by a separately reviewed QA admission. This is not proof
 * that the caller authenticated a Docker mount or stopped concurrent writers. */
export interface ReviewedLogicalBundleRoot {path:string;device:string;inode:string;}

/** Require the same real directory recorded by admission, inside workspace.
 * This check detects replacement between checkpoints; it is not a lock. */
export function assertReviewedLogicalBundleRoot(workspace:string,pin:ReviewedLogicalBundleRoot):string {
 const fail=()=>{throw new DomainError(409,'LOGICAL_BUNDLE_ROOT_CHANGED','A raiz lógica diverge da identidade revisada.');};
 try{
  if(!pin||!isAbsolute(pin.path)||resolve(pin.path)!==pin.path||!/^[0-9]+$/.test(pin.device)||!/^[0-9]+$/.test(pin.inode))return fail();
  const work=realpathSync(workspace),root=realpathSync(pin.path),rel=relative(work,root);
  if(root!==pin.path||!rel||rel==='..'||rel.startsWith('..'+sep)||isAbsolute(rel))return fail();
  const info=lstatSync(root,{bigint:true});
  if(!info.isDirectory()||info.isSymbolicLink()||String(info.dev)!==pin.device||String(info.ino)!==pin.inode)return fail();
  return root;
 }catch(error){if(error instanceof DomainError)throw error;return fail();}
}
