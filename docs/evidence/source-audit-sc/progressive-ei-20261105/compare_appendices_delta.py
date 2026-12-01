#!/usr/bin/env python3
"""Compare printed occurrence texts, before/after a bounded virtual SC delta.

Code is used solely to group printed occurrences; it does not infer position,
equivalence, coverage or deduplication. No publication or receipt is written.
"""
from pathlib import Path
from collections import defaultdict,Counter
import gzip, json, unicodedata
from sc_ei_typography_delta import apply_patch,BASE,BASE_SHA,PENDING_ID,digest
ROOT=Path(__file__).resolve().parents[4];DIR=Path(__file__).resolve().parent
PINS={
 'manifest':('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json',BASE_SHA),
 'inventory':('docs/evidence/source-audit-sc/progressive-ei-20261105/code-occurrences.json','f57ed4af8624f510cbc24298bffee5c3d12db378e0d05d2735f0c76c7ef511ca'),
 'binding':('docs/evidence/source-audit-sc/progressive-ei-20261105/eca-occurrence-binding-v2.json','0987faefbbcdb1e2b24e63eec47a11d912beffad6653dc49d828923e0f026ce9'),
 'delta':('docs/evidence/source-audit-sc/progressive-ei-20261105/text-delta-draft-v2.json','dddb672a16b3598b0ef6df06eca1f22b406bc8594344444e975b83ed2dc0c4a8')}
MODULE_SHA='6a685a4c2c9e2fa450adc1c90917175e52543b9e4446cfb06ffdfc87fe9807a2'
def load():
 d={}
 for key,(path,sha) in PINS.items():
  data=(ROOT/path).read_bytes()
  if digest(data)!=sha:raise ValueError('pin mismatch: '+key)
  d[key]=data
 return d

def compare():
 if digest((ROOT/'pipeline/sc_ei_typography_delta.py').read_bytes())!=MODULE_SHA:raise ValueError('delta module mismatch')
 b=load();m=json.loads(b['manifest']);inv=json.loads(b['inventory']);binding=json.loads(b['binding'])
 if m.get('id')!=BASE or binding.get('manifest_sha256')!=BASE_SHA or binding.get('source_id')!='sc-cb-eief-2019-atual':raise ValueError('binding identity mismatch')
 matches=[p for p in m['parts'] if p.get('kind')=='items' and p['path'].endswith('/items-00053.jsonl.gz')]
 if len(matches)!=1:raise ValueError('shard missing')
 part=matches[0];z=(ROOT/part['path']).read_bytes();raw=gzip.decompress(z)
 if (len(z)!=part['bytes'] or digest(z)!=part['sha256'] or len(raw)!=part['decoded_bytes'] or digest(raw)!=part['decoded_sha256']):raise ValueError('shard bytes mismatch')
 items=[json.loads(line) for line in raw.splitlines()]
 if len(items)!=part['records']:raise ValueError('shard count mismatch')
 after=apply_patch(items,b['delta'],expected_sha256=PINS['delta'][1],base_id=BASE,base_sha256=BASE_SHA)
 original={x['id']:x for x in items};updated={x['id']:x for x in after}
 if len(original)!=len(items):raise ValueError('duplicate ID in shard')
 groups=defaultdict(list);seen=set()
 for row in binding['bindings']:
  item_id=row['id'];item=original.get(item_id);post=updated.get(item_id);page=row['page'];code=row['code']
  if item_id in seen or not item or item.get('source_id')!=binding['source_id'] or item.get('code')!=code:raise ValueError('binding mismatch')
  ev=[e for e in item.get('evidence',[]) if e.get('source_id')==binding['source_id'] and e.get('page')==page]
  if len(ev)!=1 or ev[0].get('excerpt')!=item.get('text'):raise ValueError('ambiguous locator')
  appendix='A' if 127<=page<=141 else 'B' if 142<=page<=155 else None
  if not appendix:raise ValueError('outside appendix')
  seen.add(item_id);groups[code].append({'appendix':appendix,'page':page,'item_id':item_id,'text_before_sha256':digest(item['text'].encode()),'text_virtual_sha256':digest(post['text'].encode()),'text_changed':item['text']!=post['text'],'pending_glyph':item_id==PENDING_ID})
 if len(seen)!=180:raise ValueError('unexpected occurrence count')
 for appendix in ('A','B'):
  observed=Counter((r['code'],r['page']) for r in binding['bindings'] if (127<=r['page']<=141 if appendix=='A' else 142<=r['page']<=155))
  source=Counter((r['printed_code'],r['physical_page']) for r in inv['appendix_'+appendix.lower()]['rows'])
  if observed!=source:raise ValueError('occurrence mismatch '+appendix)
 result=[]
 for code,rows in sorted(groups.items()):
  a=[x for x in rows if x['appendix']=='A'];c=[x for x in rows if x['appendix']=='B']
  before=len({x['text_before_sha256'] for x in rows})==1;post=len({x['text_virtual_sha256'] for x in rows})==1
  result.append({'code':code,'occurrences':rows,'a_count':len(a),'b_count':len(c),'same_raw_text_sha256':before,'same_virtual_text_sha256':post})
 if digest((ROOT/'pipeline/sc_ei_typography_delta.py').read_bytes())!=MODULE_SHA:raise ValueError('delta module changed')
 return {'kind':'sc-appendices-virtual-delta-comparison-not-census','publication':BASE,'source_id':binding['source_id'],
  'pins':{**{k:v[1] for k,v in PINS.items()},'delta_module':MODULE_SHA},'script_sha256':digest(Path(__file__).read_bytes()),
  'group_count':len(result),'occurrence_count':sum(len(r['occurrences']) for r in result),'groups':result,
  'summary':{'both_appendices':sum(r['a_count']>0 and r['b_count']>0 for r in result),
   'a_only':sum(r['a_count']>0 and r['b_count']==0 for r in result),
   'b_only':sum(r['a_count']==0 and r['b_count']>0 for r in result),
   'repeated_in_a':sum(r['a_count']>1 for r in result),
   'both_with_different_virtual_text_bytes':sum(r['a_count']>0 and r['b_count']>0 and not r['same_virtual_text_sha256'] for r in result)},
  'risks':['Code groups are not proof that occurrences are equivalent or safely deduplicable.',
   'Source occurrence scan uses native exact-code extraction and does not establish a complete independent learning census.',
   'Page 142 glyph case remains pending; physical column conflict page 147 remains unresolved.',
   '39 text fixes remain drafts pending visual review of each clip; existing source context is unchanged.',
   'Positions, samples, relations, global uniqueness, successor and progressive acceptance are not proven.']}
if __name__=='__main__':
 result=compare();out=DIR/'appendix-delta-comparison-v2.json';data=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
 with out.open('xb') as f:f.write(data)
 print(json.dumps({'path':str(out.relative_to(ROOT)),'sha256':digest(data),'summary':result['summary']}))
