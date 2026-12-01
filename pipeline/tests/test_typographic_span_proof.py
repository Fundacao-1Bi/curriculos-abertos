import copy,hashlib,json,sys,unittest
from pathlib import Path
import pymupdf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from typographic_span_proof import verify_typographic_span_package


def digest(b): return hashlib.sha256(b).hexdigest()
def encoded(v): return json.dumps(v,ensure_ascii=False,sort_keys=True).encode()

class ProofTest(unittest.TestCase):
 def setUp(self):
  pdf=pymupdf.open();p=pdf.new_page();p.insert_text((60,60),'im-');p.insert_text((60,75),'portancia')
  self.pdf=pdf.tobytes();pdf.close();self.ph=digest(self.pdf)
  pdf=pymupdf.open(stream=self.pdf,filetype='pdf');raw=pdf[0].get_text('text',clip=pymupdf.Rect([50,45,200,85]));pdf.close();assert 'im-\nportancia' in raw
  item_id='ca:s:section:k';before='A im- portancia e bem-estar.';after='A importancia e bem-estar.';start=before.index('im- portancia')
  ev={'source_id':'s','page':1,'bbox':[50,45,200,85]}
  self.side={'artifact_sha256':self.ph,'items':[{'source_id':'s','key':'k','code':'C','text':before}]}
  self.sample={'artifact_sha256':self.ph,'manifest_sha256':'manifest','samples':[{'item_id':item_id,'source_id':'s','code':'C','text_sha256':digest(before.encode()),'evidence':[ev]}]}
  self.row={'item_id':item_id,'source_id':'s','code':'C','before_text':before,'before_text_sha256':digest(before.encode()),'proposed_text':after,'proposed_text_sha256':digest(after.encode()),'position_change':False,'code_change':False,'changes':[{'start':start,'end':start+len('im- portancia'),'printed_flattened':'im- portancia','replacement':'importancia','decision':'join','decision_actor_id':'proposer','primary_evidence':[dict(ev,literal_physical_boundary='im-\nportancia',clip_text_sha256=digest(raw.encode()))]}]}
  self.candidate={'kind':'isolated-proposal-not-integrated','source_id':'s','source_sha256':self.ph,'base_manifest_sha256':'manifest','items':[self.row]}
  self.review={'source_sha256':self.ph,'result':'pass_with_limits','actor_id':'independent','actor_type':'automated','samples':1,'decisions':1,'items':[{'item_id':item_id,'code':'C','page':1,'non_target_text_unchanged':True,'code_and_position_change_not_requested':True,'joins':[{'stored':'im- portancia','adjudicated_word':'importancia','source_line_boundary_confirmed':True,'semantic_decision':'reviewed'}]}]}
 def runproof(self):
  sample=encoded(self.sample);side=encoded(self.side);self.candidate['sample_sidecar_sha256']=digest(sample);self.candidate['input_sidecar_sha256']=digest(side);candidate=encoded(self.candidate);self.review['candidate_sha256']=digest(candidate);review=encoded(self.review)
  blobs={'candidate':candidate,'review':review,'sample':sample,'source_sidecar':side,'pdf':self.pdf}
  return verify_typographic_span_package(candidate_bytes=candidate,review_bytes=review,sample_bytes=sample,source_sidecar_bytes=side,pdf_bytes=self.pdf,expected_hashes={k:digest(v) for k,v in blobs.items()})
 def test_exact_approved_edit_preserves_compound(self):
  self.assertEqual(self.runproof()['verified_spans'],1)
 def test_changed_code_position_and_extra_text_fail_even_if_rehashed(self):
  for mutation in ('code','position','extra'):
   with self.subTest(mutation=mutation):
    old=copy.deepcopy(self.row)
    if mutation=='code':self.row['code']='other'
    if mutation=='position':self.row['position_change']=True
    if mutation=='extra':self.row['proposed_text']+='!';self.row['proposed_text_sha256']=digest(self.row['proposed_text'].encode())
    with self.assertRaises(ValueError):self.runproof()
    self.row.clear();self.row.update(old)
 def test_wrong_page_box_source_or_line_fail(self):
  for mutation in ('page','bbox','source','line'):
   with self.subTest(mutation=mutation):
    e=self.row['changes'][0]['primary_evidence'][0];old=copy.deepcopy(e)
    if mutation=='page':e['page']=2
    if mutation=='bbox':e['bbox']=[0,0,1,1]
    if mutation=='source':e['source_id']='other'
    if mutation=='line':e['literal_physical_boundary']='im- portancia'
    with self.assertRaises(ValueError):self.runproof()
    e.clear();e.update(old)
 def test_unreviewed_join_and_unchanged_decision_fail(self):
  self.review['items'][0]['joins'][0]['adjudicated_word']='wrong'
  with self.assertRaises(ValueError):self.runproof()
  self.review['items'][0]['joins'][0]['adjudicated_word']='importancia';self.row['changes'][0]['decision']='unresolved'
  with self.assertRaises(ValueError):self.runproof()
 def test_outer_hash_mismatch_fails(self):
  with self.assertRaises(ValueError):
   verify_typographic_span_package(candidate_bytes=b'{}',review_bytes=b'{}',sample_bytes=b'{}',source_sidecar_bytes=b'{}',pdf_bytes=b'bad',expected_hashes={k:'0'*64 for k in ['candidate','review','sample','source_sidecar','pdf']})

if __name__=='__main__': unittest.main()
