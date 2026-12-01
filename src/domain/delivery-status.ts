import {isLearningKind} from './item-kinds';
import type {Stage} from '../shared/contracts';

export interface AvailableKindCount {kind:string; item_count:number; stages:unknown}
export type DeliveryStatus='integral'|'available'|'pending'|'blocked';
const STAGES:Stage[]=['EI','EF','EM'];

/** Availability is a read-model fact, never approval of the progressive release gate. */
export function deliveryStatus(counts:readonly AvailableKindCount[],integralReady:boolean,criticalErrors:readonly unknown[]=[]){
 let learning_item_count=0;
 const stages=new Set<Stage>();
 for(const row of counts){
  if(!isLearningKind(row.kind)||!Number.isSafeInteger(row.item_count)||row.item_count<=0||!Array.isArray(row.stages))continue;
  const valid=row.stages.filter((stage):stage is Stage=>STAGES.includes(stage as Stage));
  if(!valid.length)continue;
  learning_item_count+=row.item_count;
  valid.forEach(stage=>stages.add(stage));
 }
 const blocked=criticalErrors.length>0;
 const integral_ready=integralReady&&!blocked;
 const delivery_status:DeliveryStatus=blocked?'blocked':integral_ready?'integral':learning_item_count>0?'available':'pending';
 return{learning_item_count,available_stages:STAGES.filter(stage=>stages.has(stage)),integral_ready,delivery_status};
}

export const DELIVERY_STATUS_LABELS:Record<DeliveryStatus,string>={
 integral:'Reconciliação integral verificada',
 available:'Aprendizagens disponíveis; reconciliação em andamento',
 pending:'Aprendizagens ainda não disponibilizadas',
 blocked:'Problemas críticos de cobertura registrados',
};
