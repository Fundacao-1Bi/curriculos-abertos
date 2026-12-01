import assert from 'node:assert/strict';
import type {ReviewedFile} from './qa-reviewed-copy-file';

/** Validate the complete immutable inventory before creating any file. */
export function reviewedCopyBytes(files:ReviewedFile[],growth:number,budget:{required_free_bytes:number;reserve_bytes?:number}):number {
 assert.ok(Array.isArray(files)&&files.length>0&&files.length<=2000,'Invalid copy inventory');
 assert.ok(Number.isSafeInteger(growth)&&growth>=0&&Number.isSafeInteger(budget.required_free_bytes)&&Number.isSafeInteger(budget.reserve_bytes),'Invalid copy budget');
 const names=new Set<string>();let total=0;
 for(const file of files){
  assert.ok(file&&typeof file.path==='string'&&file.path.length>0&&!file.path.includes('\\')&&!file.path.startsWith('/')&&!file.path.split('/').some(x=>!x||x==='.'||x==='..')&&/^[a-f0-9]{64}$/.test(file.sha256)&&Number.isSafeInteger(file.bytes)&&file.bytes>=0,'Invalid copy item');
  assert.ok(!names.has(file.path),'Duplicate copy path');names.add(file.path);
  total+=file.bytes;assert.ok(Number.isSafeInteger(total),'Copy size overflow');
 }
 assert.ok(growth>=total,'Copy inventory exceeds estimated growth');
 assert.ok(budget.required_free_bytes-(budget.reserve_bytes??0)>=growth,'Copy exceeds reserved growth budget');
 return total;
}
