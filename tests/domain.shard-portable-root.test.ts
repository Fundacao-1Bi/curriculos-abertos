import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdir,mkdtemp,rm,symlink} from 'node:fs/promises';
import {resolve} from 'node:path';
import {writeShardedArtifact,type ShardedArtifactHeader} from '../src/domain/shard-writer';
import {shardRecords,verifyShardedManifest} from '../src/domain/shards';
import type {Learning,Source} from '../src/shared/contracts';

const source:Source={id:'portable-source',uf:'BR',title:'Fixture',issuer:'Fixture',official_url:'https://example.org',artifact_url:'https://example.org/a.pdf',stages:['EF'],components:['Matemática'],edition:'test',document_date:null,homologation_date:null,application_period:null,document_type:'test',normative_parts:['test'],redistribution:'test',collected_at:null,sha256:null,local_path:null,status:'test'};
const header:ShardedArtifactHeader={id:'portable-fixture',schema_version:'1.0.0',created_at:'2026-01-01T00:00:00Z',extraction_revision:'test',mapping_revision:'test',sources:[source],coverage:[],changelog:[]};
const item:Learning={id:'portable-item',curriculum_id:source.id,source_id:source.id,uf:'BR',code:'P-1',text:'Fixture local',normalized_text:'',editorial_note:null,kind:'habilidade',parent_id:null,positions:[{stage:'EF',component:'Matemática',area:null,years:[5],year_label:'5º',age_group:null,period:null}],evidence:[{source_id:source.id,page:1,printed_page:null,section:null,excerpt:'Fixture local'}],extraction_revision:'test'};
async function* one(){yield item;} async function* none(){}
const drain=async(iterator:AsyncIterable<unknown>)=>{const rows=[];for await(const row of iterator)rows.push(row);return rows;};

test('explicit logical shard root roundtrips and rejects foreign, malformed and escaping paths',async()=>{
 await mkdir('var',{recursive:true});const sandbox=await mkdtemp(resolve('var','portable-root-test-'));
 try{const root=resolve(sandbox,'storage'),directory=resolve(root,'candidate');await mkdir(root);
  const out=await writeShardedArtifact(header,{items:one(),relations:none()},{root,directory,logicalBundlePaths:true});
  const part=out.manifest.parts[0];assert.equal(part.path,'data/bundles/candidate/items-00001.jsonl.gz');
  assert.deepEqual(await drain(shardRecords(part,root,undefined,{logicalBundlePaths:true})),[item]);
  assert.deepEqual(await verifyShardedManifest(out.manifest,root,{logicalBundlePaths:true}),{item_count:1,relation_count:0,source_count:1});
  // Identical logical names in different physical mounts do not identify the
  // same artifact: the pinned part checksum must reject the other mount.
  const shadow=resolve(sandbox,'shadow');await mkdir(shadow);
  async function* other(){yield {...item,text:'Texto de outra raiz'};}
  const otherOut=await writeShardedArtifact(header,{items:other(),relations:none()},{root:shadow,directory:resolve(shadow,'candidate'),logicalBundlePaths:true});
  assert.equal(otherOut.manifest.parts[0].path,part.path);
  await assert.rejects(()=>drain(shardRecords(part,shadow,undefined,{logicalBundlePaths:true})),/Checksum|Tamanho/);
  await assert.rejects(()=>verifyShardedManifest(out.manifest,shadow,{logicalBundlePaths:true}));
  assert.deepEqual(await drain(shardRecords(otherOut.manifest.parts[0],shadow,undefined,{logicalBundlePaths:true})),[{...item,text:'Texto de outra raiz'}]);
  for(const path of ['data/bundles/../other.jsonl.gz','data/bundles//other.jsonl.gz','data/bundles/./other.jsonl.gz','data/bundles/\\other.jsonl.gz','data/other/x.jsonl.gz','/data/bundles/x.jsonl.gz'])await assert.rejects(()=>drain(shardRecords({...part,path},root,undefined,{logicalBundlePaths:true})));
  const wrong=resolve(sandbox,'wrong');await mkdir(wrong);await assert.rejects(()=>drain(shardRecords(part,wrong,undefined,{logicalBundlePaths:true})));
  await symlink(directory,resolve(wrong,'candidate'));await assert.rejects(()=>drain(shardRecords(part,wrong,undefined,{logicalBundlePaths:true})),/fora da raiz/);
 }finally{await rm(sandbox,{recursive:true,force:true});}
});
