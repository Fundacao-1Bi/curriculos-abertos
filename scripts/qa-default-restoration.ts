type QaPointer={publication_id:string;event_id:string|null;event_publication:string|null;event_actor:string|null};
function assertReadableQaPointer(observed:QaPointer|null):asserts observed is QaPointer {
 if(!observed||typeof observed.publication_id!=='string'||!observed.publication_id||!(observed.event_id===null||(typeof observed.event_id==='string'&&/^[1-9]\d*$/.test(observed.event_id))))throw new Error('Cannot verify the current publication and its event; retain pointer for review');
}
export function verifyOwnedQaPointer(observed:QaPointer|null,owned:string[],actor:string|null) {
 assertReadableQaPointer(observed);
 if(!owned.includes(observed.publication_id))throw new Error('Current publication is not owned by this QA; retain pointer for review');
 if(!actor||!observed.event_id||observed.event_actor!==actor||observed.event_publication!==observed.publication_id)throw new Error('Current publication event is not attributable to this QA; retain pointer for review');
 return {publication:observed.publication_id,event:observed.event_id};
}
/** Restore a QA-owned default only if the pointer and its event are unchanged. */
export async function restoreQaDefault(input:{original:string;owned:string[];actor:string|null;read:()=>Promise<QaPointer|null>;restore:(expected:{publication:string;event:string|null})=>Promise<unknown>}) {
 const observed=await input.read();
 assertReadableQaPointer(observed);
 if(observed.publication_id===input.original)return;
 await input.restore(verifyOwnedQaPointer(observed,input.owned,input.actor));
}
