/** Bounded sample preservation inside the source-update transaction.
 * The caller must have loaded the exact RAW into ingestion_raw_items in the
 * same repeatable-read transaction and pinned both base and RAW identities.
 */
import type pg from 'pg';
import {DomainError} from './errors';
import {planSamplePreservation} from './sample-preservation';

type Row=Record<string,unknown>;
type Source={id:string};
export async function preserveSamplesInTransaction(input:{
 client:Pick<pg.PoolClient,'query'>;
 base:{publication:string;artifact_sha256:string};raw:{publication:string;artifact_sha256:string};
 target_source_ids:string[];base_sources:Source[];candidate_sources:Source[];
 base_samples:Row[];raw_samples:Row[];
}) {
 const ids=[...new Set([...input.base_samples,...input.raw_samples].map(s=>s.item_id))];
 if(ids.some(id=>typeof id!=='string'||!id)||ids.length>10000)
  throw new DomainError(409,'UPDATE_SAMPLE_SCOPE_INVALID','Amostras alvo excedem o limite ou têm ID inválido.');
 const candidate=new Map<string,Row>(),base=new Map<string,Row>();
 // Keep the bounded batches inside one snapshot. PostgreSQL compares complete
 // JSONB values: JS number parsing alone can silently round large numbers.
 for(let i=0;i<ids.length;i+=500){
  const batch=ids.slice(i,i+500) as string[];
  const rawRows=await input.client.query('SELECT id,payload FROM ingestion_raw_items WHERE id=ANY($1::text[]) AND source_id=ANY($2::text[])',[batch,input.target_source_ids]);
  for(const row of rawRows.rows)candidate.set(row.id,row.payload as Row);
  const baseRows=await input.client.query('SELECT b.id,b.payload,(r.payload=b.payload) AS unchanged FROM items b LEFT JOIN ingestion_raw_items r ON r.id=b.id WHERE b.publication_id=$1 AND b.id=ANY($2::text[]) AND b.source_id=ANY($3::text[])',[input.base.publication,batch,input.target_source_ids]);
  for(const row of baseRows.rows)if(row.unchanged===true)base.set(row.id,row.payload as Row);
 }
 try{
  return planSamplePreservation({base:input.base,raw:input.raw,target_source_ids:input.target_source_ids,
   base_sources:new Map(input.base_sources.map(s=>[s.id,s as unknown as Row])),
   candidate_sources:new Map(input.candidate_sources.map(s=>[s.id,s as unknown as Row])),
   base_items:base,candidate_items:candidate,base_samples:input.base_samples,raw_samples:input.raw_samples});
 }catch(error){
  throw new DomainError(409,'UPDATE_SAMPLE_PRESERVATION_INVALID','Não foi possível preservar as amostras com seus vínculos: '+(error instanceof Error?error.message:'erro desconhecido'));
 }
}
