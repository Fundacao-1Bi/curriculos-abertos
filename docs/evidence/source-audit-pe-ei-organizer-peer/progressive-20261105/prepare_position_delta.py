#!/usr/bin/env python3
"""PE EI source-level age position proposal against two pinned ECA shards.

No corpus, active manifest, receipt, or publication is changed. The 44 unmatched
objectives and other source records are intentionally left untouched.
"""
from pathlib import Path
import copy, gzip, hashlib, json, re, unicodedata
import fitz
from validate_artifact import validators

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PINS = {
 'manifest': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'pdf': ('data/raw/PE/pe-curriculo-ei.pdf','a54f4801045b826ef20700074495ebea9b4b145bcabbdb24bd217845914a64d3'),
 'sidecar': ('data/manifests/uncoded/pe-ei-objectives-items.json','3325af8e84729ac9791208a5953cb9cbc2aee9dbe343f5221dd6863ef7e2ddd5'),
 'census': ('docs/evidence/source-audit-pe-ei-organizer-peer/primary-census.json','f7dd4d6d796172f36f808b717304a5064fea203b7f9aac9b350630739808ff00'),
 'binding': ('docs/evidence/source-audit-pe-ei-organizer-peer/progressive-20261105/eca-binding.json','14a02cd9f755e851bf83068b1efdd3ac6689757a114a3158f98271d062e704d8'),
}

def sha(x): return hashlib.sha256(x).hexdigest()
def canon(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def compact(x): return re.sub(r'\s+','',unicodedata.normalize('NFC',x or '')).casefold()
def read_pins():
 out={}
 for name,(path,digest) in PINS.items():
  b=(ROOT/path).read_bytes()
  if sha(b)!=digest: raise ValueError('pin differs: '+name)
  out[name]=b
 return out

def make_delta():
 b=read_pins(); manifest=json.loads(b['manifest']); binding=json.loads(b['binding']); sidecar=json.loads(b['sidecar']); census=json.loads(b['census'])
 if manifest['id']!='ca-update-eca79f490623fc39addc954989d5e83f' or binding['publication']!=manifest['id']: raise ValueError('base mismatch')
 cells={x['code']:x for x in census['cells']}; side={x['key']:x for x in sidecar if x.get('kind')=='objetivo_aprendizagem'}
 if len(cells)!=115 or len(side)!=115: raise ValueError('census/sidecar count')
 records={}; parts=[]
 for number in (36,37):
  found=[x for x in manifest['parts'] if x['kind']=='items' and x['path'].endswith(f'/items-{number:05}.jsonl.gz')]
  if len(found)!=1: raise ValueError('shard identity')
  part=found[0]; z=(ROOT/part['path']).read_bytes(); raw=gzip.decompress(z)
  if len(z)!=part['bytes'] or sha(z)!=part['sha256'] or len(raw)!=part['decoded_bytes'] or sha(raw)!=part['decoded_sha256']: raise ValueError('shard hash')
  rows=[json.loads(line) for line in raw.splitlines()]
  if len(rows)!=part['records']: raise ValueError('shard count')
  for item in rows:
   if item['id'] in records: raise ValueError('duplicate id in examined shards')
   records[item['id']]=item
  parts.append({'path':part['path'],'sha256':part['sha256'],'decoded_sha256':part['decoded_sha256'],'records':part['records']})
 schema=validators(ROOT,manifest['schema_version'])['Learning']; doc=fitz.open(stream=b['pdf'],filetype='pdf'); patch=[]
 event={'actor_type':'automated','actor_id':'agent:pe-ei-position-binding-20261105','method':'printed_cell_field_and_document_age_legend','at':'2026-11-05T07:22:24Z','result':'pending_documentary_review'}
 for row in binding['objectives']:
  matches=row['matching_code_and_text_ids']
  if len(matches)!=1: continue
  if len(row['matching_code_ids'])!=1: raise ValueError('ambiguous code')
  old=records[matches[0]]; source=side[row['sidecar_key']]; cell=cells[row['code']]
  pos=source['positions']; current=old['positions']
  if (old['source_id']!='pe-curriculo-ei' or old['uf']!='PE' or old['kind']!='objetivo_aprendizagem' or old['code']!=source['code'] or old['code']!=cell['code'] or compact(old['text'])!=compact(source['text']) or len(pos)!=1 or len(current)!=1 or current[0].get('age_group') is not None or current[0].get('stage')!='EI' or current[0].get('component')!=pos[0].get('component') or source['page']!=cell['page']): raise ValueError('record binding')
  evidence=source['evidence']; head=source['source_context']['field_header_evidence']; age=source['source_context']['age_group_rule_evidence']
  if (len(evidence)!=2 or evidence[0]['page']!=source['page'] or type(head['page']) is not int or type(age['page']) is not int): raise ValueError('evidence structure')
  clip=doc[source['page']-1].get_text('text',clip=fitz.Rect(evidence[0]['bbox'])); header=doc[head['page']-1].get_text('text',clip=fitz.Rect(head['bbox'])); legend=doc[age['page']-1].get_text('text')
  if any(not compact(x) for x in (old['code'],source['text'],head['excerpt'],age['excerpt'])) or compact(old['code']) not in compact(clip) or compact(source['text']) not in compact(clip) or compact(head['excerpt']) not in compact(header) or compact(age['excerpt']) not in compact(legend): raise ValueError('source clip missing')
  if pos[0]['age_group']!=row['age_group'] or pos[0]['component']!=row['component'] or source['parent_key']!=f"age-{cell['age_group_from_table_heading']:02}-field-{cell['field_from_printed_column'].lower()}": raise ValueError('age or field mismatch')
  new=copy.deepcopy(old); newpos=copy.deepcopy(current[0]); newpos['age_group']=pos[0]['age_group'];newpos['position_origin']='explicit_source_organizer_header_and_code_legend';newpos['position_note']='Campo documentado pelo cabeçalho da coluna; faixa documentada pela legenda do identificador impresso.';newpos['position_evidence']=copy.deepcopy(pos[0]['position_evidence']);newpos['component_heading_evidence']=copy.deepcopy(head);new['positions']=[newpos];new['review_events']=copy.deepcopy(old['review_events'])+[event];schema.validate(new)
  patch.append({'item_id':old['id'],'code':old['code'],'page':source['page'],'preimage_sha256':sha(canon(old)),'postimage_sha256':sha(canon(new)),'before_positions':old['positions'],'after_positions':new['positions'],'review_event':event,'text_sha256':sha(old['text'].encode())})
 if len(patch)!=71 or len({x['item_id'] for x in patch})!=71: raise ValueError('expected 71 unique positions')
 return {'kind':'source-level-position-delta-not-receipt','publication':manifest['id'],'source_id':'pe-curriculo-ei','pins':{k:v[1] for k,v in PINS.items()},'script_sha256':sha(Path(__file__).read_bytes()),'parts':parts,'count':len(patch),'patch':patch,'limitations':['71 positions only; 44 unmatched objectives and all other records remain untouched.','Age derives from the source explicit identifier legend and field from the printed column, not an unproven generic code rule.','Automated native text clipping; not independent visual or pedagogical review.','Only two item shards examined; no global uniqueness, relation or successor preservation proof.','Distribution chain and present applicability remain unverified; no receipt, approval or publication.']}

if __name__=='__main__':
 result=make_delta(); path=HERE/'position-delta-proposal.json'
 with path.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 print(json.dumps({'path':str(path.relative_to(ROOT)),'sha256':sha(path.read_bytes()),'count':result['count']}))
