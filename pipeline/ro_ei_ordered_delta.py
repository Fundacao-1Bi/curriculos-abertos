"""Apply the reviewed RO EI patch against fixed inputs, in memory only.

The three existing page-65 items physically precede the next age heading but
were ordered after it by the original extraction. A fractional interval keeps
all other source orders and identities stable. This is not an ingestion entry.
"""
from __future__ import annotations
import copy, gzip, hashlib, json
from pathlib import Path
from ro_ei_source_delta import apply_to_adapter, canonical

PINS={
 'adapter':('data/manifests/uncoded/ro-ei-complete-primary.json','614d26c2a9ef233ad290d0b879a934954a7eaa9be0eca209c31177b539e9d8a7'),
 'patch':('var/jobs/ro-ei-source-patch-20261105/source-patch-v2.json','6fa25bd35b261445a5588b2bb5f357d801853344badd8d480f507eaa8e66b8e1'),
 'collision':('var/jobs/ro-ei-id-scan-20261105/report.json','db2a70d77632e48c7d02b25a1e941a00b6e1b9f573355cbaa71cfd4022b5d54e'),
 'review':('docs/evidence/ro-ei-p74-p97-correction-20261105/page65-independent-review.json','b586c9e3e24e96ce1f8f04de201f1bca5f5535321d9306199270f61baff80368'),
 'base':('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
}
ADAPTER_CANON='e3c5ca38ebdaa6c22aa1ff34ef45374c832d0a2e257dbf0bbe0617dd214ae770'
PATCH_CANON='3dfab8852eb541bcb6ea3e58c7d1e2a7232f0c5fe5ed8ac3bcea537868d8514c'
BASE='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
MOVES=(('code-p65-16-1',93,81.2),('code-p65-17-1',94,81.4),('code-p65-18-1',95,81.6),('manual-p65-ei02o07-3',None,81.8))

def _read_pinned(root:Path, key:str):
 path,sha=PINS[key]; raw=(root/path).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=sha: raise ValueError('pin mismatch: '+key)
 return json.loads(raw)

def _verify_base_source(root:Path, base, adapter):
 """Bind affected preimages to the actual verified ECA part, not an adapter alone."""
 parts=[p for p in base['parts'] if p.get('path','').endswith('/items-00050.jsonl.gz')]
 if len(parts)!=1:raise ValueError('base part missing')
 part=parts[0];expected='3af7a7e22a840e0c406e8224ed2c699afb94c3fcea8325badd636563ee9ebffe'
 if part.get('sha256')!=expected:raise ValueError('base part hash mismatch')
 raw=(root/part['path']).read_bytes()
 if len(raw)!=part['bytes'] or hashlib.sha256(raw).hexdigest()!=expected:raise ValueError('base part bytes mismatch')
 decoded=gzip.decompress(raw)
 if len(decoded)!=part['decoded_bytes'] or hashlib.sha256(decoded).hexdigest()!=part['decoded_sha256']:raise ValueError('base decoded part mismatch')
 keys={'code-p65-16-1','code-p65-17-1','code-p65-18-1','code-p74-17-1','contexto-pagina-65','campo-eo-idade-03','code-p64-12-1'}
 wanted={'ca:ro-rcro-ei:section:'+k:k for k in keys};found={};lines=decoded.splitlines()
 if len(lines)!=part['records']:raise ValueError('base part count mismatch')
 for line in lines:
  row=json.loads(line);key=wanted.get(row.get('id'))
  if key:
   if key in found:raise ValueError('duplicate base item')
   found[key]=row
 if set(found)!=keys:raise ValueError('base item missing')
 bykey={i['key']:i for i in adapter['items']}
 for key,row in found.items():
  item=bykey[key]
  for field in ('text','code','positions','source_order'):
   if row.get(field)!=item.get(field):raise ValueError('base preimage mismatch: '+key+' '+field)
  evidence=copy.deepcopy(item['evidence']);evidence[0]['locator']=item['locator']
  if row.get('evidence')!=evidence:raise ValueError('base evidence mismatch: '+key)
  parent='ca:ro-rcro-ei:section:'+item['parent_key'] if item.get('parent_key') else None
  if row.get('parent_id')!=parent:raise ValueError('base parent mismatch: '+key)

def apply_reviewed(root:Path):
 """Use fixed, reviewed artifacts, never a caller-supplied digest as authority."""
 adapter,patch,scan,review,base=(_read_pinned(root,k) for k in ('adapter','patch','collision','review','base'))
 if (scan.get('manifest_sha256')!=BASE or scan.get('status')!='clear'
     or scan.get('id_collisions')!=[] or scan.get('same_source_exact_code_matches')!=[]
     or patch.get('binding',{}).get('manifest_sha256')!=BASE
     or review.get('proposal_sha256')!=PINS_PROPOSAL
     or base.get('id')!='ca-update-eca79f490623fc39addc954989d5e83f'): raise ValueError('review or base binding mismatch')
 _verify_base_source(root,base,adapter)
 result=apply_to_adapter(adapter,patch,expected_adapter_sha256=ADAPTER_CANON,expected_patch_sha256=PATCH_CANON)
 bykey={x['key']:x for x in result['items']}
 if len(bykey)!=len(result['items']): raise ValueError('duplicate key')
 heading=bykey['campo-eo-idade-03']; predecessor=bykey['code-p64-12-1']
 if heading.get('source_order')!=82 or predecessor.get('source_order')!=81 or heading.get('page')!=65:
  raise ValueError('ordering anchors changed')
 heading_y=heading['evidence'][0]['bbox'][1]
 if not (isinstance(heading_y,(int,float)) and not isinstance(heading_y,bool)):
  raise ValueError('invalid heading geometry')
 moving={k for k,_,_ in MOVES}
 for item in result['items']:
  o=item.get('source_order')
  if item['key'] not in moving and isinstance(o,(int,float)) and not isinstance(o,bool) and 81<o<82:
   raise ValueError('reserved ordering interval occupied')
 # Restore the heading continuation already retained in context; do not delete it there.
 context=bykey['contexto-pagina-65']; tail=[e for e in context['evidence'] if e.get('excerpt')=='11 meses)']
 if len(tail)!=1 or heading['text']!='Crianças pequenas (4 anos a 5 anos e' or len(heading['evidence'])!=1:
  raise ValueError('heading preimage or continuation mismatch')
 fragment=copy.deepcopy(tail[0]);fragment['locator']='ro-ei:campo-eo-idade-03:fragment:2';fragment['section']='campo-eo-idade-03'
 heading['text']+='\n'+fragment['excerpt'];heading['evidence'].append(fragment)
 previous_y=-1
 for key,old,new in MOVES:
  item=bykey[key]; ev=item['evidence'][0]; bbox=ev.get('bbox')
  if item.get('source_order')!=old or item.get('page')!=65 or ev.get('page')!=65 or not isinstance(bbox,list) or len(bbox)!=4:
   raise ValueError('item precondition changed: '+key)
  y=bbox[1]; end=bbox[3]
  if any(not isinstance(n,(int,float)) or isinstance(n,bool) for n in bbox) or not (previous_y < y < end < heading_y):
   raise ValueError('physical order mismatch: '+key)
  previous_y=y;item['source_order']=new
 # Only these four orders, footer text/evidence and the added item may differ.
 original={x['key']:x for x in adapter['items']}; expected_moved={k for k,_,_ in MOVES[:-1]}
 for key,before in original.items():
  after=bykey[key]
  if key in expected_moved:
   expected=copy.deepcopy(before); expected['source_order']=next(n for k,_,n in MOVES if k==key)
   if after!=expected:raise ValueError('unexpected order-side change')
  elif key=='campo-eo-idade-03':
   expected=copy.deepcopy(before);expected['text']+='\n'+fragment['excerpt'];expected['evidence'].append(fragment)
   if after!=expected:raise ValueError('unexpected heading change')
  elif key!='code-p74-17-1' and after!=before:raise ValueError('unexpected source change')
 return result

PINS_PROPOSAL='6872a015cb7a1d84685ca08f7160b219a12a18ffb81da9983bbf9f7bd14c748a'
