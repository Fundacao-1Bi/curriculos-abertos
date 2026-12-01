import type { Learning } from '../shared/contracts';

/** A documentary pointer is not a hierarchy edge or a curricular relation.
 * Resolve only within the exact publication and source of the target item. */
export async function documentaryContext(query:{query:(sql:string,values:unknown[])=>Promise<{rows:{payload:Learning}[]}>}, publication:string, item:Learning) {
 if (!item.code) return {items:[] as Learning[],has_more:false};
 const found=await query.query(`SELECT c.payload FROM items c
 WHERE c.publication_id=$1 AND c.source_id=$2 AND c.curriculum_id=$3 AND c.uf=$4
   AND c.kind='secao_normativa' AND c.payload ? 'context_for_item_id' AND c.payload->>'context_for_item_id'=$5
   AND c.payload->>'context_for_code'=$6
 ORDER BY c.id LIMIT 51`,[publication,item.source_id,item.curriculum_id,item.uf,item.id,item.code]);
 return {items:found.rows.slice(0,50).map(row=>row.payload),has_more:found.rows.length>50};
}
