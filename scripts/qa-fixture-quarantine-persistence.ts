/** Exclusive, durable records within an authenticated private run directory. */
import assert from 'node:assert/strict';
import {closeSync,constants,fsyncSync,lstatSync,openSync,realpathSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';

export function persistQuarantineRecord(directory:string,name:'quarantine-intent.json'|'quarantine-receipt.json',record:Record<string,unknown>){
 assert.equal(realpathSync(directory),directory,'Quarantine directory must be canonical');
 const before=lstatSync(directory,{bigint:true});
 assert.ok(before.isDirectory()&&!before.isSymbolicLink()&&(before.mode&0o777n)===0o700n,'Quarantine directory must be private');
 if(process.getuid!==undefined)assert.equal(before.uid,BigInt(process.getuid()),'Quarantine directory owner differs');
 const file=join(directory,name),fd=openSync(file,constants.O_WRONLY|constants.O_CREAT|constants.O_EXCL|constants.O_NOFOLLOW,0o600);
 try{writeFileSync(fd,JSON.stringify(record)+'\n');fsyncSync(fd);}finally{closeSync(fd);}
 const current=lstatSync(directory,{bigint:true});assert.ok(current.dev===before.dev&&current.ino===before.ino,'Quarantine directory changed');
 const parent=openSync(directory,constants.O_RDONLY|constants.O_NOFOLLOW);
 try{fsyncSync(parent);}finally{closeSync(parent);}
}
