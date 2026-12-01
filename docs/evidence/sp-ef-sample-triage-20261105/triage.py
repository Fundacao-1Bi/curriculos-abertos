#!/usr/bin/env python3
"""Triage historical drafts for future review; does not approve or install samples."""
import json, hashlib
from pathlib import Path
R=Path(__file__).resolve().parents[3]
D=R/'docs/evidence/progressive-census-sp-eief-20261105/sample-review'
files={'sidecar':D/'sample-sidecar.json','hyphenation':D/'hyphenation-diagnostic.json','preservation':R/'docs/evidence/common-base-20261105/sp-preservation.json','manifest':R/'data/bundles/common-base-20261105/snapshot.manifest.json'}
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(files['manifest'])=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
s=json.loads(files['sidecar'].read_text());h=json.loads(files['hyphenation'].read_text());assert h['sample_sidecar_sha256']==sha(files['sidecar'])
bad={x['item_id'] for x in h['sample_items']}
rows=[{'component':x['component'],'year':x['year_stratum'],'item_id':x['item_id'],'page':x['page'],'text_sha256':x['text_sha256'],'line_wrap_candidate':x['item_id'] in bad,'position_review_method':x.get('position_review_method')} for x in s['samples']]
out={'inputs':{k:{'path':str(v.relative_to(R)),'sha256':sha(v)} for k,v in files.items()},'rows':rows,'counts':{'drafts':len(rows),'line_wrap_candidate':sum(x['line_wrap_candidate'] for x in rows)},'limits':['Historical sample candidates are not bound to a current receipt or installed; unchanged SP preservation is separate evidence, not an individual fresh verification.','No sample is approved: text, component, year, region and position scope need independent review on the current item and pinned PDF.','Absence from historical hyphenation findings does not prove lexical correctness.','This triage does not establish census completeness or progressive readiness.']}
p=Path(__file__).with_name('triage.json')
with p.open('x') as f: json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
