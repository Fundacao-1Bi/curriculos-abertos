/** Verify the worker's live runtime against the five pinned ACE-01/SP caches. */
import assert from 'node:assert/strict';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {pool} from '../src/db/client';
import {compose,loadCleanState} from './qa-production';
import {withQaRun,spAcceptanceRunScope} from './qa-executor';

const sourceIds=[
 'sp-curriculo-eief-isbn',
 'sp-curriculo-em-isbn',
 'sp-educacao-digital-midiatica-2026',
 'sp-seduc156-corpo-2026',
 'sp-seduc156-anexos-matrizes-2026',
].sort();
const expectedRuntime={python:'3.11.15',implementation:'CPython',pymupdf:'1.26.7',pillow:'13.0.0'};
const report:{schema_version:number;actor_type:'automated';started_at:string;completed_at?:string;publication:string;publication_sha256:string;image:string;image_id:string;source_tree_sha256:string;runtime?:unknown;cache_rows?:unknown[];passed:boolean;error?:string;evidence_path?:string}={
 schema_version:1,actor_type:'automated',started_at:new Date().toISOString(),publication:'',publication_sha256:'',image:'',image_id:'',source_tree_sha256:'',passed:false,
};

await withQaRun({kind:'sp-acceptance',purpose:'Read-only verification of live worker runtime and five pinned SP extraction cache fingerprints',requiresDocker:true,...spAcceptanceRunScope()},async run=>{
 const state=loadCleanState();
 run.reserve({stage:'read-only-cache-fingerprint-probe',required_free_bytes:64*1024**2,reserve_bytes:64*1024**2});
 const reportPath=resolve('docs/evidence',`sp-cache-compatibility-${run.record.id}.json`);
 const evidence=run.registerResource({kind:'file',id:reportPath,path:reportPath,owned:true,disposition:'retain',metadata:{purpose:'immutable worker cache compatibility evidence'}});
 report.publication=state.publication;report.image=state.image;report.image_id=state.image_id;report.source_tree_sha256=state.source_tree_sha256;
 run.setInputs({publication:state.publication,publication_sha256:state.artifact?.manifest_sha256??'',image_id:state.image_id,source_tree_sha256:state.source_tree_sha256,sources:sourceIds.join(',')});
 try{
  assert.equal(state.publication,'ca-41c0553542d47d558786','Cache probe must stay pinned to the designated local base.');
  assert.equal(state.artifact?.manifest_sha256,'23e96c1871d109c424a1f279ad30ad465bce82a6bcf0d9e1ae85d3e77ffff850');
  await run.assertQaDatabase(statement=>pool.query(statement),state.project,state.base_url);
  const current=(await pool.query("SELECT p.id,p.sha256,v.status FROM current_publication c JOIN publications p ON p.id=c.publication_id JOIN publication_visibility v ON v.publication_id=p.id WHERE c.singleton=true")).rows[0] as {id:string;sha256:string;status:string}|undefined;
  assert.deepEqual(current,{id:state.publication,sha256:state.artifact.manifest_sha256,status:'published'},'The live isolated QA default changed since its installation receipt.');
  report.publication_sha256=current.sha256;

  const probe=`import json,sys\nsys.path.insert(0,'/app/pipeline')\nimport ingest\nids=${JSON.stringify(sourceIds)}\nsources={source['id']:source for source in ingest.load_sources()}\nruntime=ingest.runtime_identity()\nrows=[]\nfor source_id in ids:\n source=sources[source_id]\n path=ingest.ROOT/'data'/'extracted'/f\"{source['sha256']}-{ingest.EXTRACTION_REVISION}.json\"\n record=ingest.read_extraction_cache(path)\n expected=ingest.extraction_config_hash(source)\n parser_expected=ingest.parser_fingerprint(source)\n rows.append({'source_id':source_id,'cache_exists':path.is_file(),'checksum_valid':record is not None,'embedded_source_id':record.get('source_id') if record else None,'source_sha256_matches':record.get('sha256')==source.get('sha256') if record else False,'revision_matches':record.get('extraction_revision')==ingest.EXTRACTION_REVISION if record else False,'config_sha256':record.get('extraction_config_sha256') if record else None,'expected_config_sha256':expected,'config_matches':record.get('extraction_config_sha256')==expected if record else False,'parser_fingerprint_matches':record.get('parser_fingerprint')==parser_expected if record else False,'page_count':record.get('page_count') if record else None,'item_count':len(record.get('items',[])) if record else None})\nprint(json.dumps({'runtime':runtime,'rows':rows},sort_keys=True))`;
  const raw=String(compose(state,['exec','-T','worker','/opt/venv/bin/python','-c',probe],{supervised:true,timeout:5*60*1000,dockerProbeService:'db'})).trim();
  const payload=JSON.parse(raw) as {runtime:Record<string,string>;rows:Record<string,unknown>[]};
  report.runtime=payload.runtime;report.cache_rows=payload.rows;
  assert.deepEqual(payload.runtime,expectedRuntime,'The live worker runtime does not match the pinned cache runtime.');
  assert.deepEqual(payload.rows.map(row=>row.source_id).sort(),sourceIds);
  for(const row of payload.rows){
   assert.equal(row.cache_exists,true,`${row.source_id}: cache missing.`);
   assert.equal(row.checksum_valid,true,`${row.source_id}: cache checksum missing or invalid.`);
   assert.equal(row.embedded_source_id,row.source_id,`${row.source_id}: cache embeds a different source ID.`);
   assert.equal(row.source_sha256_matches,true,`${row.source_id}: cache is bound to another artifact.`);
   assert.equal(row.revision_matches,true,`${row.source_id}: extraction revision changed.`);
   assert.equal(row.config_matches,true,`${row.source_id}: extraction configuration is stale.`);
   assert.equal(row.parser_fingerprint_matches,true,`${row.source_id}: parser fingerprint is stale.`);
  }
  report.passed=true;
 }catch(error){report.error=error instanceof Error?error.message:String(error);throw error;}
 finally{
  report.completed_at=new Date().toISOString();report.evidence_path=reportPath;
  await mkdir('docs/evidence',{recursive:true});await writeFile(reportPath,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  run.markResource(evidence,'created');run.recordReport('sp-cache-compatibility',report);await pool.end();
  console.log(JSON.stringify(report,null,2));
 }
});
