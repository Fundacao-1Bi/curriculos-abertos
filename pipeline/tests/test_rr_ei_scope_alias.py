import copy
import json
import unittest
from pathlib import Path
from rr_ei_scope_alias import compile_alias_reviewer, SOURCE, PDF_SHA

ROOT=Path(__file__).resolve().parents[2]
MANIFEST=(ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json').read_bytes()
REVIEW=(ROOT/'docs/evidence/source-audit-rr/progressive-20261105/rr-alias-eca-independent-review-20261105.json').read_bytes()

DRAFT=(ROOT/'docs/evidence/source-audit-rr/progressive-20261105/ei-census-and-samples-draft-v4.json').read_bytes()

class AliasTests(unittest.TestCase):
 def setUp(self):
  self.reviewer=compile_alias_reviewer(MANIFEST,REVIEW,DRAFT)
  self.source={'id':SOURCE,'sha256':PDF_SHA}
  row=json.loads(REVIEW)['mappings'][0]
  self.item={'id':row['item_ids'][0], 'source_id':SOURCE, 'uf':'RR', 'positions':[{'stage':'EI','component':row['source_label'],'field':row['source_label'],'position_evidence':{'field':{'source_id':SOURCE,'page':row['header_pages'][0]}}}]}
  self.expected=row['proposed_component']
 def test_exact_review_only_and_no_mutation(self):
  before=copy.deepcopy(self.item)
  self.assertEqual(self.reviewer(self.item,self.source),self.expected)
  self.assertEqual(self.item,before)
 def test_foreign_item_scope_or_position_does_not_match(self):
  for what in ('id','uf','source','stage','component','field','page','bool_page','evidence_source'):
   item=copy.deepcopy(self.item); source=copy.deepcopy(self.source); p=item['positions'][0]; e=p['position_evidence']['field']
   if what=='id': item['id']+='other'
   if what=='uf': item['uf']='RO'
   if what=='source': source['id']='other'
   if what=='stage': p['stage']='EF'
   if what=='component': p['component']='Corpo, gestos e movimentos'
   if what=='field': p['field']='other'
   if what=='page': e['page']+=1
   if what=='bool_page': e['page']=True
   if what=='evidence_source': e['source_id']='other'
   with self.subTest(what=what): self.assertIsNone(self.reviewer(item,source))
 def test_proof_and_base_must_match_exact_bytes(self):
  with self.assertRaises(ValueError): compile_alias_reviewer(MANIFEST+b' ',REVIEW,DRAFT)
  with self.assertRaises(ValueError): compile_alias_reviewer(MANIFEST,REVIEW+b' ',DRAFT)
  with self.assertRaises(ValueError): compile_alias_reviewer(MANIFEST,REVIEW,DRAFT+b' ')
 def test_shared_heading_group_cannot_swap_page(self):
  row=json.loads(REVIEW)['mappings'][3]; item=copy.deepcopy(self.item); item['id']=row['item_ids'][0]; p=item['positions'][0];p['component']=row['source_label'];p['field']=row['source_label'];p['position_evidence']['field']['page']=92
  self.assertIsNone(self.reviewer(item,self.source))

if __name__=='__main__':unittest.main()
