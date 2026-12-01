#!/usr/bin/env python3
"""Bind PE EI sample drafts to a virtual, source-level position delta."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent
PINS={'position-delta-proposal.json':'0a396be9182dca679c6582b84b9de39b7568e2ae2a6f3dd1798014a758496ec6','sample-drafts.json':'6f687565bdd53de525835144139f28a2852c6c5fe2aac3a320b521570c4b6a3c'}
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 data={}
 for name,pin in PINS.items():
  raw=(HERE/name).read_bytes()
  if sha(raw)!=pin:raise ValueError('pin mismatch '+name)
  data[name]=json.loads(raw)
 delta=data['position-delta-proposal.json'];samples=data['sample-drafts.json'];items={p['item_id']:p for p in delta['patch']}
 if len(items)!=71 or len(samples['drafts'])!=14 or samples['publication']!=delta['publication']:raise ValueError('scope mismatch')
 out=[]; strata=set()
 for draft in samples['drafts']:
  p=items.get(draft['item_id']); pos=draft['reviewed_sidecar_position']
  if not p or p['code']!=draft['code'] or p['text_sha256']!=draft['text_sha256'] or p['page']!=draft['page'] or p['before_positions']!=draft['candidate_position'] or p['after_positions'][0]['age_group']!=pos['age_group'] or p['after_positions'][0]['component']!=pos['component']:raise ValueError('sample mismatch')
  key=(pos['component'],pos['age_group'])
  if key in strata:raise ValueError('duplicate stratum')
  strata.add(key);out.append({'item_id':draft['item_id'],'code':draft['code'],'page':draft['page'],'text_sha256':draft['text_sha256'],'postimage_sha256':p['postimage_sha256'],'post_positions':p['after_positions'],'status':'virtual_draft_not_accepted'})
 report={'status':'virtual_drafts_not_accepted','source_id':delta['source_id'],'publication':delta['publication'],'pins':PINS,'script_sha256':sha(Path(__file__).read_bytes()),'samples':out,'missing_strata':samples['missing_strata'],'limitations':['Positions and samples remain proposals; no successor, receipt or gate evaluation.','Text/position checked against proposal, not a complete source or UF audit.','Evidence is based on automated document reading; independent visual review remains necessary.']}
 path=HERE/'post-delta-sample-binding.json'
 with path.open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
 print(json.dumps({'path':str(path),'sha256':sha(path.read_bytes()),'samples':len(out)}))
if __name__=='__main__':main()
