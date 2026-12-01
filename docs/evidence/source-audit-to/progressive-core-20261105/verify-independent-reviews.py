#!/usr/bin/env python3
"""Verify two independent, source-bound lexical reviews; never install delta."""
import copy,hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'pipeline'))
import pymupdf
P=pathlib.Path(__file__).resolve().parent
files={'candidate':P/'soft-hyphen-delta-candidate.json','a':ROOT/'var/jobs/to-soft-hyphen-peer-a-20261105/peer-review.json','b':ROOT/'var/jobs/to-ei-review-b-20261105/peer-review.json','pdf':ROOT/'data/raw/TO/to-dct-ei.pdf','structural':P/'soft-hyphen-delta-verification.json'}
pins={'candidate':'0b29314bc05a837820c283aff34bd69aa8a8f4e38c8ab875a9c522a9a5a5d732','a':'f4898d01dbe96fb10adb1fa1a58c8f55c02c2406205d8a4d373ad9336c4eb486','b':'5d8d71229039d1cb96c47b7e8996c562226cf049f01be7cfeacf2615f3188372','pdf':'42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc','structural':'2ff1bd36447967e87068afa187f7c4d67b44e5a817cd0bfc437d29ac8c346d99'}
def sha(value):return hashlib.sha256(value).hexdigest()
for k,v in pins.items():
 if sha(files[k].read_bytes())!=v:raise ValueError('input pin mismatch '+k)
candidate=json.loads(files['candidate'].read_bytes()); a=json.loads(files['a'].read_bytes());b=json.loads(files['b'].read_bytes());struct=json.loads(files['structural'].read_bytes())
if not struct.get('passed') or struct.get('candidate_sha256')!=pins['candidate']:raise ValueError('structural proof mismatch')
# Recompute each peer's native PDF cell hash against the original pinned PDF.
with pymupdf.open(files['pdf']) as pdf:
 byid={e['item_id']:e for e in candidate['entries']}
 for name,review in [('a',a),('b',b)]:
  for item in review['items']:
   e=byid[item['item_id']];ev=e['literal_evidence'][0];page=pdf[ev['page']-1];box=pymupdf.Rect(ev['bbox'])
   if not page.rect.contains(box):raise ValueError('bbox outside source')
   clip=page.get_text('text',clip=box,sort=name=='b')
   expected=item['clip_sha256'] if name=='a' else item['pdf_cell_text_sha256']
   if sha(clip.encode())!=expected or ' '.join(e['before_text'].split()) not in ' '.join(clip.split()):raise ValueError('peer text or PDF cell mismatch')
  for sample in review.get('visual_sample_pages',review.get('visual_samples',[])):
   path=(ROOT/sample['path']).resolve()
   if not path.is_relative_to(ROOT) or sha(path.read_bytes())!=sample['sha256']:raise ValueError('visual sample changed')

def validate(x,ra,rb):
 errors=[];expected={e['item_id']:e for e in x['entries']}; seen=set(); count=0
 if len(expected)!=len(x['entries']) or len(expected)!=88:errors.append('candidate_items')
 if (ra.get('result')!='pass_with_limits' or rb.get('result')!='pass_with_limits' or rb.get('unresolved')!=[] or
     ra.get('actor_type')!='automated' or rb.get('actor_type')!='automated' or not ra.get('actor_id') or not rb.get('actor_id') or ra['actor_id']==rb['actor_id'] or
     ra.get('candidate_sha256')!=pins['candidate'] or rb.get('candidate_sha256')!=pins['candidate'] or
     ra.get('source_sha256')!=pins['pdf'] or rb.get('source_sha256')!=pins['pdf']):errors.append('peer_identity')
 for name,review in [('a',ra),('b',rb)]:
  if len(review.get('items',[]))!=(41 if name=='a' else 47):errors.append('peer_item_count')
  for v in review.get('items',[]):
   key=v.get('item_id');e=expected.get(key)
   if not e or key in seen:errors.append('peer_item_missing_or_duplicate');continue
   seen.add(key)
   if any(v.get(k)!=e.get(k) for k in ('code','field','page','before_sha256','proposed_sha256')):errors.append('peer_item_binding')
   if name=='a' and v.get('source_bbox')!=e['literal_evidence'][0]['bbox']:errors.append('peer_bbox_binding')
   decisions=v.get('decisions',[])
   if len(decisions)!=len(e['boundaries']):errors.append('peer_boundary_count');continue
   for d,edge in zip(decisions,e['boundaries']):
    left=edge['preceding_token'];right=edge['following_token']; joined=left+right
    if name=='a':
     ok=(d.get('start')==edge['start'] and d.get('end')==edge['end'] and d.get('preceding_token')==left and d.get('following_token')==right and d.get('decision')=='remove_only_soft_hyphen_and_newline' and d.get('result')==joined)
    else:
     ok=(d.get('start')==edge['start'] and d.get('left')==left and d.get('right')==right and d.get('decision')=='remove_soft_hyphen_and_linebreak' and d.get('joined')==joined and d.get('lexical_hyphen_preserved')==(right.startswith('-') or '-' in left or '-' in right))
    if not ok:errors.append('peer_boundary_binding')
    count+=1
 if seen!=set(expected) or count!=190:errors.append('review_coverage')
 return sorted(set(errors))
issues=validate(candidate,a,b)
if issues:raise ValueError('review mismatch '+str(issues))
mutations={
 'candidate_omission':lambda x,y,z:x['entries'].pop(),
 'overlapping_review':lambda x,y,z:z['items'].append(copy.deepcopy(y['items'][0])),
 'reviewed_code_changed':lambda x,y,z:y['items'][0].update(code='EI99XX99'),
 'original_text_hash_changed':lambda x,y,z:y['items'][0].update(before_sha256='0'*64),
 'proposed_text_hash_changed':lambda x,y,z:z['items'][0].update(proposed_sha256='0'*64),
 'one_boundary_rejected':lambda x,y,z:y['items'][0]['decisions'][0].update(decision='unresolved'),
 'one_token_changed':lambda x,y,z:z['items'][0]['decisions'][0].update(right='x'),
 'same_reviewer':lambda x,y,z:z.update(actor_id=y['actor_id']),
 'unresolved_boundary':lambda x,y,z:z.update(unresolved=['example']),
 'source_pdf_changed':lambda x,y,z:y.update(source_sha256='0'*64),
}
results={}
for name,mut in mutations.items():
 x,y,z=copy.deepcopy(candidate),copy.deepcopy(a),copy.deepcopy(b);mut(x,y,z);results[name]=validate(x,y,z)
 if not results[name]:raise ValueError('negative control accepted '+name)
print(json.dumps({'actor_type':'automated','candidate_sha256':pins['candidate'],'source_sha256':pins['pdf'],'review_a_sha256':pins['a'],'review_b_sha256':pins['b'],'structural_verification_sha256':pins['structural'],'reviewers':[a['actor_id'],b['actor_id']],'reviewed_items':len(candidate['entries']),'reviewed_boundaries':sum(len(e['boundaries']) for e in candidate['entries']),'source_pdf_cells_reverified':88,'visual_pages_sampled':[54,58,69,76,79,95],'unresolved':[],'controls_rejected':len(results),'controls':results,'passed':True,'limits':['Agent reviews are automated, not human pedagogical review.','Native source text was checked for every cell, but visual inspection was stratified, not every page.','This is a reviewed source-level delta, not source/UF/national acceptance.','No adapter, cache, receipt, bundle or publication was modified.']},ensure_ascii=False,indent=2))
