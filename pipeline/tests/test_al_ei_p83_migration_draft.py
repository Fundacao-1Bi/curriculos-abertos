import copy
import importlib.util
import unittest
from pathlib import Path

PATH=Path(__file__).resolve().parents[2]/'docs/evidence/source-audit-al-ei-progressive-20261105/prepare-p83-migration-draft.py'
spec=importlib.util.spec_from_file_location('al_p83_draft',PATH)
module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)

class MigrationDraftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.draft=module.load()
    def args(self):
        old=copy.deepcopy(self.draft['retire_item']['preimage'])
        rels=[copy.deepcopy(x['preimage']) for x in self.draft['relation_edits']]
        # Obtain the specific item from the pinned shard, not reconstructed data.
        import gzip,json
        root=module.ROOT
        m=json.loads(module.BASE.read_bytes()); part=next(p for p in m['parts'] if p['path'].endswith('/items-00004.jsonl.gz'))
        raw=(root/part['path']).read_bytes(); self.assertEqual(module.digest(raw),part['sha256'])
        decoded=gzip.decompress(raw); self.assertEqual(module.digest(decoded),part['decoded_sha256'])
        keep=next(x for x in map(json.loads,decoded.splitlines()) if x.get('id')==module.KEEP)
        return old,keep,rels,copy.deepcopy(self.draft['sample_action']['original'])
    def test_preserves_relation_members_and_reanchors_contaminated_evidence(self):
        old,keep,rels,sample=self.args(); draft=module.plan(old,keep,rels,sample)
        for entry in draft['relation_edits']:
            post=entry['postimage']; self.assertEqual([m['item_id'] for m in post['members']],[module.BR,module.KEEP])
            if post['rule_id']=='literal-national-code': self.assertEqual(post['evidence'],keep['evidence'])
        self.assertFalse(draft['sample_action']['approved'])
    def test_refuses_removed_member_or_incorrect_source(self):
        old,keep,rels,sample=self.args(); rels[0]['members'].pop()
        with self.assertRaises(AssertionError): module.plan(old,keep,rels,sample)
        old,keep,rels,sample=self.args(); keep['source_id']='other'
        with self.assertRaises(AssertionError): module.plan(old,keep,rels,sample)
    def test_refuses_wrong_relation_evidence_or_sample(self):
        old,keep,rels,sample=self.args(); next(r for r in rels if r['rule_id']=='literal-national-code')['evidence'][0]['page']=84
        with self.assertRaises(AssertionError): module.plan(old,keep,rels,sample)
        old,keep,rels,sample=self.args(); sample['extraction_flags']=[]
        with self.assertRaises(AssertionError): module.plan(old,keep,rels,sample)

if __name__=='__main__': unittest.main()
