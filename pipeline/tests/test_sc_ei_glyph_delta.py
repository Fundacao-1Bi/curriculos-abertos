import copy
import gzip
import json
import unittest
from pathlib import Path

from sc_ei_glyph_delta import PENDING_ID, build_glyph_delta

ROOT=Path(__file__).resolve().parents[2]
EVIDENCE=ROOT/'docs/evidence/source-audit-sc/progressive-ei-20261105'

class GlyphDraftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.proposal=(EVIDENCE/'typography-proposal.json').read_bytes()
        cls.review=(EVIDENCE/'ei01cg02-p142-glyph-review-20261105.json').read_bytes()
        manifest=json.loads((ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json').read_bytes())
        part=next(p for p in manifest['parts'] if p.get('kind')=='items' and p['path'].endswith('/items-00053.jsonl.gz'))
        with gzip.open(ROOT/part['path'],'rt',encoding='utf8') as stream:
            cls.item=next(x for x in map(json.loads,stream) if x['id']==PENDING_ID)

    def test_patch_preserves_original_and_context(self):
        original=copy.deepcopy(self.item)
        draft,post=build_glyph_delta([self.item],self.proposal,self.review)
        self.assertEqual(self.item,original)
        self.assertEqual(post['text'],post['evidence'][0]['excerpt'])
        self.assertEqual(post['source_context'],original['source_context'])
        self.assertEqual(post['positions'],original['positions'])
        self.assertEqual(draft['item_id'],PENDING_ID)

    def test_rejects_changed_inputs_item_and_evidence(self):
        for proposal,review in [(self.proposal+b' ',self.review),(self.proposal,self.review+b' ')]:
            with self.assertRaises(ValueError): build_glyph_delta([self.item],proposal,review)
        for change in ('text','bbox','duplicates'):
            altered=copy.deepcopy(self.item)
            if change=='text': altered['text']+='x'
            if change=='bbox': altered['evidence'][0]['bbox'][0]+=1
            items=[altered,altered] if change=='duplicates' else [altered]
            with self.assertRaises(ValueError): build_glyph_delta(items,self.proposal,self.review)

if __name__=='__main__': unittest.main()
