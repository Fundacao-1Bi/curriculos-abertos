/** Bind a future fixed quarantine child to a particular lease and target.
 * This is not a sandbox against processes able to read the lease token. */
import {createHash,createHmac} from 'node:crypto';

export function fixtureQuarantineLeaseAuthority(token:string,root:string,runId:string,pinsJson:string){
 const pinsSha256=createHash('sha256').update(pinsJson).digest('hex');
 const message=JSON.stringify(['curriculos/qa-fixture-quarantine-v1',root,runId,pinsSha256]);
 return {scope:'curriculos/qa-fixture-quarantine-v1',pins_sha256:pinsSha256,proof:createHmac('sha256',token).update(message).digest('hex')};
}
