/** Fixed-entry binding; not a boundary against a process that can read the
 * lease token or modify private workspace files. */
import {createHash,createHmac} from 'node:crypto';
export function barrierReadLeaseAuthority(token:string,root:string,runId:string,pinsJson:string){
 const pinsSha256=createHash('sha256').update(pinsJson).digest('hex');
 const message=JSON.stringify(['curriculos/qa-retained-barrier-read-v1',root,runId,pinsSha256]);
 return {scope:'curriculos/qa-retained-barrier-read-v1',pins_sha256:pinsSha256,proof:createHmac('sha256',token).update(message).digest('hex')};
}
