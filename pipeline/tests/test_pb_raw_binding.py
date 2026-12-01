"""Receipt-bound PB transformer input rejects omitted or invented context."""
import copy,gzip,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'pipeline'))
from distribution import canonical
from pb_biology_update import _bind_complete_raw

def sha(value):return hashlib.sha256(value).hexdigest()

class RawBindingTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);bundle=self.root/'data/bundles';bundle.mkdir(parents=True)
  self.source={'id':'pb-pcem','uf':'PB','sha256':'a'*64};self.items=[{'id':'a','source_id':'pb-pcem','value':1},{'id':'b','source_id':'pb-pcem','value':2}]
  self.relations=[{'id':'r','members':[{'item_id':'a','role':'source'},{'item_id':'b','role':'target'}]}];self.samples=[{'item_id':'a'}]
  self.parts=[];self.identities={}
  for kind,rows in [('items',self.items),('relations',self.relations)]:
   raw=b''.join(canonical(x)+b'\n' for x in rows);compressed=gzip.compress(raw,mtime=0);name=f'{kind}-0001.jsonl.gz';(bundle/name).write_bytes(compressed)
   self.parts.append({'kind':kind,'path':'data/bundles/'+name,'sha256':sha(compressed),'bytes':len(compressed),
    'decoded_sha256':sha(raw),'decoded_bytes':len(raw),'records':len(rows)})
   self.identities[f'{kind}_jsonl_sha256']=sha(raw)
  self.manifest={'id':'fixture-raw','format':'curriculos-abertos/sharded-v1','publication_kind':'source_update_receipt',
   'base_publication':'fixture-base','base_publication_sha256':'b'*64,'target_source_ids':['pb-pcem'],
   'sources':[self.source],'item_count':len(self.items),'relation_count':len(self.relations),'parts':self.parts,
   'content_identity':self.identities,'verification':{'samples':self.samples}}
  self.manifest_path=bundle/'fixture.manifest.json';self.write_manifest()
 def tearDown(self):self.temp.cleanup()
 def write_manifest(self):
  data=json.dumps(self.manifest,sort_keys=True,separators=(',',':')).encode();self.manifest_path.write_bytes(data);self.digest=sha(data)
 def bind(self,items=None,relations=None,samples=None,source=None):
  with patch('validate_artifact.validate_artifact',return_value={'artifact_sha256':self.digest}):
   return _bind_complete_raw(self.root,self.items if items is None else items,self.relations if relations is None else relations,
    self.samples if samples is None else samples,self.source if source is None else source,'data/bundles/fixture.manifest.json',self.digest)
 def test_exact_collections_bind(self):
  value=self.bind();self.assertEqual(value['id'],'fixture-raw');self.assertEqual(value['artifact_sha256'],self.digest)
 def test_invented_or_reordered_items_are_rejected(self):
  fake=copy.deepcopy(self.items);fake[1]['value']=999
  with self.assertRaisesRegex(ValueError,'record mismatch'):self.bind(items=fake)
  with self.assertRaisesRegex(ValueError,'record mismatch'):self.bind(items=list(reversed(self.items)))
 def test_omitted_or_modified_relations_and_samples_are_rejected(self):
  with self.assertRaisesRegex(ValueError,'counts'):self.bind(relations=[])
  fake=copy.deepcopy(self.relations);fake[0]['members'][0]['item_id']='other'
  with self.assertRaisesRegex(ValueError,'record mismatch'):self.bind(relations=fake)
  with self.assertRaisesRegex(ValueError,'sample collection'):self.bind(samples=[])
 def test_source_and_pin_mismatch_are_rejected(self):
  source=copy.deepcopy(self.source);source['sha256']='c'*64
  with self.assertRaisesRegex(ValueError,'source metadata'):self.bind(source=source)
  with self.assertRaisesRegex(ValueError,'checksum mismatch'):
   _bind_complete_raw(self.root,self.items,self.relations,self.samples,self.source,'data/bundles/fixture.manifest.json','0'*64)
 def test_corrupt_shard_and_path_escape_are_rejected(self):
  shard=self.root/self.parts[0]['path'];shard.write_bytes(shard.read_bytes()[:-1]+b'x')
  with self.assertRaisesRegex(ValueError,'compressed shard'):self.bind()
  self.manifest['parts'][0]['path']='../../escape';self.write_manifest()
  with self.assertRaisesRegex(ValueError,'outside bundle'):self.bind()

if __name__=='__main__':unittest.main()
