#!/usr/bin/env python3
"""Propose only page 64 grouping corrections from physical section headings."""
import collections,copy,hashlib,json,re
from pathlib import Path
import pymupdf
ROOT=Path(__file__).resolve().parents[3];adapter='data/manifests/uncoded/ro-ei-complete-primary.json';pdf='data/raw/RO/ro-rcro-ei.pdf'
def digest(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
def canonical(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
d=json.loads((ROOT/adapter).read_text());assert digest(pdf)==d['artifact_sha256'];items=d['items']
heads=collections.defaultdict(list)
for i in items:
 if i['kind']=='grupo_etario':
  p=i['positions'][0];heads[p['component']].append((i['page'],i['evidence'][0]['bbox'][1],i['key'],p['age_group']))
mismatch=[]
for i in items:
 if i['kind']!='objetivo_aprendizagem' or not i.get('code'):continue
 pos=i['positions'][0];loc=(i['page'],i['evidence'][0]['bbox'][1]);prev=[h for h in heads[pos['component']] if h[:2]<=loc];assert prev
 h=max(prev)
 if pos['age_group']!=h[3]:mismatch.append({'key':i['key'],'code':i['code'],'page':i['page'],'current_parent':i['parent_key'],'preceding_header':h[2]})
with pymupdf.open(ROOT/pdf) as doc:
 p63=doc[62].get_text();p64=doc[63].get_text();p65=doc[64].get_text()
 assert 'Crianças bem pequenas' in p63 and 'EI02EO03' in p63 and 'EI02EO04' in p64 and 'EI01EO06' in p64 and 'EI02EO07' in p65
 affected=[i for i in items if i['page']==64 and i.get('code') and re.fullmatch(r'(?:EI01EO06|RO\.EI01EO06\.d\.0[1-5])',i['code'])]; assert len(affected)==6
 changes=[]
 for i in affected:
  assert i['code'] in p64 and i['parent_key']=='campo-eo-idade-01' and i['positions'][0]['age_group']=='Bebês (zero a 1 ano e 6 meses)'
  new=copy.deepcopy(i);new['parent_key']='campo-eo-idade-02';new['positions'][0]['age_group']='Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'
  changes.append({'key':i['key'],'item_id':'ca:ro-rcro-ei:section:'+i['key'],'before_sha256':canonical(i),'after_sha256':canonical(new),'changed_fields':['parent_key','positions[0].age_group'],'after':new})
obj={'status':'proposal_not_installed','source_id':'ro-rcro-ei','source_sha256':digest(pdf),'adapter_sha256':digest(adapter),'changes':changes,
 'primary_structure':{'age_heading_page':63,'items_page':64,'next_age_heading_page':65,'reason':'physical source section; printed EI01 identifiers are preserved'},
 'heading_order_scan':{'scope':'coded objective records with 15 adapter heading anchors, ordered by page and bounding box; anchors require independent primary verification','mismatch_count':len(mismatch),'mismatches':mismatch,'limitation':'Not a review of uncoded records, omitted headings, visual reading order, text or all source risks.'},
 'preservation':['No active adapter, cache, receipt, bundle or publication changed.','IDs, text, printed codes and all fields apart from parent and age are preserved.'],
 'remaining':['Independent source visual review of heading, continuation and six items.','Reconcile primary-source contradictory codes and provenance explicitly; do not silently correct printed identifiers.','Revalidate sourcewide binding, sample strata and historical receipt before integration.']}
out=Path(__file__).with_name('delta-page64-proposal.json')
if out.exists():raise SystemExit('refusing to overwrite evidence')
out.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'changes':len(changes),'heading_mismatches':len(mismatch)}))
