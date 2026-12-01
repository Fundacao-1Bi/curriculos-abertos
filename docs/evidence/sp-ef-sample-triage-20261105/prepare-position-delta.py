#!/usr/bin/env python3
"""Prepare an uninstalled, preimage-bound evidence-only proposal."""
import json,hashlib,copy
from pathlib import Path
R=Path(__file__).resolve().parents[3]
p=R/'docs/evidence/sp-ei-primary-review-20261105/current-sample-verification.json'
b=p.read_bytes();assert hashlib.sha256(b).hexdigest()=='d85e6ce4c6253f6f3f2297d142372867b129ec08bc93d1e2eeb6966fab92d830'
x=json.loads(b)['ef_requested_item']; pos=x['positions']; assert len(pos)==1
canon=lambda v: json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
new=copy.deepcopy(pos)
for page,bbox,excerpt,role in [(87,[560,224,574,644],'Área de Linguagens','area'),(87,[560,224,574,644],'Língua Portuguesa','component'),(88,[16,343,30,528],'Ensino Fundamental','stage')]:
 new[0]['position_evidence'].append({'source_id':x['source_id'],'page':page,'bbox':bbox,'excerpt':excerpt,'section':'Rótulo lateral vertical da página original','locator':f'pdf-page-{page}-vertical-{role}','method':'proposed-independent-visual-vertical-heading-v1'})
out={'schema':'sp-ef-position-evidence-proposal/1','status':'proposed_uninstalled','base_manifest_sha256':'03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55','source_sha256':'f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500','source_item_report':str(p.relative_to(R)),'source_item_report_sha256':hashlib.sha256(b).hexdigest(),'item_id':x['id'],'preimage_item_sha256':hashlib.sha256(canon(x)).hexdigest(),'preimage_positions_sha256':hashlib.sha256(canon(pos)).hexdigest(),'postimage_positions_sha256':hashlib.sha256(canon(new)).hexdigest(),'preimage_positions':pos,'proposed_positions':new,'scope':'append documentary anchors only; all other item fields unchanged','limits':['No delta application, candidate or receipt created.','Vertical text is letter-spaced in native extraction; independent visual anchor reviews required.','Scope continuity p87-88 requires independently pinned multipage scope review.','Recheck current preimage, relationships, sample and preservation within authenticated update before installation.']}
with Path(__file__).with_name('ef12lp19-position-delta-proposed.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
