import type { Source, Stage } from '../shared/contracts';
import { DomainError } from './errors';

/** A catalogue view selects records; it never changes the publication or its acceptance. */
export function catalogueStage(value: unknown): Stage | undefined {
 if(value===undefined)return undefined;
 if(value!=='EI'&&value!=='EF'&&value!=='EM')throw new DomainError(400,'INVALID_STAGE','Etapa deve ser EI, EF ou EM.');
 return value;
}

export function catalogueSources(sources: readonly Source[],stage?:Stage){
 const counts=new Map<string,number>(),stages=new Map<string,Set<Stage>>();
 for(const source of sources){
  if(stage&&!source.stages.includes(stage))continue;
  counts.set(source.uf,(counts.get(source.uf)??0)+1);
  const selected=stages.get(source.uf)??new Set<Stage>();
  source.stages.filter(value=>!stage||value===stage).forEach(value=>selected.add(value));
  stages.set(source.uf,selected);
 }
 return{counts,stages};
}
