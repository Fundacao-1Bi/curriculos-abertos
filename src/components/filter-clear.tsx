'use client';
import Link from 'next/link';

/** Clear local edits even when navigation points to the already current URL. */
export function FilterClear({href}:{href:string}) {
 return <Link href={href} onClick={event=>{
  if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
  const form=event.currentTarget.closest('form');
  if(!form)return;
  form.dispatchEvent(new Event('clear-curricular-facets'));
  for(const control of Array.from(form.elements)){
   if(control.closest('[data-curricular-facets]'))continue;
   if(control instanceof HTMLInputElement){
    if(control.name==='publication')continue;
    if(control.type==='hidden'){control.disabled=true;continue;}
    if(control.type==='checkbox'||control.type==='radio')control.checked=false;
    else control.value='';
   }else if(control instanceof HTMLSelectElement)control.selectedIndex=0;
  }
 }}>Limpar filtros</Link>;
}
