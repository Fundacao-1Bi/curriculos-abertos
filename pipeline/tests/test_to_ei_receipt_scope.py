import copy, gzip, hashlib, json, unittest
from to_ei_receipt_scope import prepare_scope


def h(b): return hashlib.sha256(b).hexdigest()
def line(x): return json.dumps(x, sort_keys=True, separators=(',',':')).encode()+b'\n'
def fixture():
    items=[{'id':'t','source_id':'to'}, {'id':'b','source_id':'br'}, {'id':'x','source_id':'other'}]
    relations=[{'id':'r','members':[{'item_id':'t'}, {'item_id':'b'}], 'evidence':[{'source_id':'to'}]},
               {'id':'outside','members':[{'item_id':'x'}], 'evidence':[]}]
    parts=[]; data={}
    for kind,records in [('items',items),('relations',relations)]:
        raw=b''.join(map(line,records)); packed=gzip.compress(raw,mtime=0);path=kind+'.gz';data[path]=packed
        parts.append({'kind':kind,'path':path,'bytes':len(packed),'sha256':h(packed),'decoded_bytes':len(raw),'decoded_sha256':h(raw),'records':len(records)})
    m={'format':'curriculos-abertos/sharded-v1','id':'base','sources':[{'id':'to','uf':'TO'},{'id':'br','uf':'BR'},{'id':'other','uf':'RO'}], 'parts':parts,'item_count':len(items),'relation_count':len(relations),'content_identity':{'items_jsonl_sha256':h(b''.join(map(line,items))),'relations_jsonl_sha256':h(b''.join(map(line,relations)))}}
    return m,data

def prepare(m,data,transform=lambda items,delta,evidence:copy.deepcopy(items)):
    raw=json.dumps(m).encode()
    return prepare_scope(raw, lambda path:data[path],b'{}',b'{}',expected_manifest_sha=h(raw),expected_base='base',target_source='to',transform=transform)

class ScopeTest(unittest.TestCase):
    def test_preserves_affected_and_context(self):
        m,d=fixture();out=prepare(m,d)
        self.assertEqual([i['id'] for i in out['items']],['b','t'])
        self.assertEqual([r['id'] for r in out['relations']],['r'])
        self.assertEqual(out['preservation']['base_item_count'],3)
        self.assertEqual(out['preservation']['affected_relation_count'],1)
    def test_rejects_corruption(self):
        m,d=fixture();d['items.gz']+=b'x'
        with self.assertRaisesRegex(ValueError,'compressed'):prepare(m,d)
    def test_rejects_unrepresentable_relations(self):
        for rel in [
            {'id':'r','members':[{'item_id':'x'}], 'evidence':[{'source_id':'to'}]},
            {'id':'r','members':[{'item_id':'x'},{'item_id':'t'}], 'evidence':[]}]:
            m,d=fixture(); rows=[rel];raw=b''.join(map(line,rows));packed=gzip.compress(raw,mtime=0)
            p=m['parts'][1];p.update(bytes=len(packed),sha256=h(packed),decoded_bytes=len(raw),decoded_sha256=h(raw),records=1)
            d['relations.gz']=packed;m['relation_count']=1;m['content_identity']['relations_jsonl_sha256']=h(raw)
            with self.assertRaises(ValueError):prepare(m,d)
    def test_rejects_wrong_manifest_pin(self):
        m,d=fixture(); raw=json.dumps(m).encode()
        with self.assertRaisesRegex(ValueError,'manifest hash'):
            prepare_scope(raw, lambda path:d[path], b'{}',b'{}', expected_manifest_sha='0'*64, expected_base='base', target_source='to',transform=lambda i,d,e:i)
    def test_transform_cannot_mutate_manifest_inputs(self):
        m,d=fixture(); original=copy.deepcopy(m)
        result=prepare(m,d)
        result['sources'][0]['id']='changed'
        self.assertEqual(m,original)
    def test_rejects_mutation_of_input_target_set(self):
        m,d=fixture()
        def destructive(items,delta,evidence):
            items.clear()
            return items
        with self.assertRaisesRegex(ValueError,'target identity'):prepare(m,d,destructive)
        def wrong_source(items,delta,evidence):
            items[0]['source_id']='br'
            return items
        with self.assertRaisesRegex(ValueError,'target identity'):prepare(m,d,wrong_source)
    def test_rejects_changed_ids_and_wrong_collection_hash(self):
        m,d=fixture()
        with self.assertRaisesRegex(ValueError,'target identity'):prepare(m,d,lambda i,d,e:[])
        m['content_identity']['items_jsonl_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'collection digest'):prepare(m,d)

if __name__=='__main__': unittest.main()
