#!/usr/bin/env python3
"""Bind existing DF EI page-column counts to an immutable ECA shard."""
import collections, gzip, hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[4]
MANIFEST='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
AUDIT='docs/evidence/source-audit-central-south/df-adapter-audit.json'
OUT=ROOT/'docs/evidence/source-audit-df/progressive-ei-20261105/column-binding.json'
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 mb=(ROOT/MANIFEST).read_bytes();assert sha(mb)=='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952';m=json.loads(mb)
 p=next(x for x in m['parts'] if x['path'].endswith('/items-00012.jsonl.gz') and x['kind']=='items');b=(ROOT/p['path']).read_bytes();assert len(b)==p['bytes'] and sha(b)==p['sha256'];dec=gzip.decompress(b);assert len(dec)==p['decoded_bytes'] and sha(dec)==p['decoded_sha256'];lines=dec.splitlines();assert len(lines)==p['records']
 items=[x for line in lines if (x:=json.loads(line)).get('source_id')=='df-cm-ei-2018' and x.get('kind')=='objetivo_aprendizagem']; assert len(items)==653 and len({x['id'] for x in items})==653
 ab=(ROOT/AUDIT).read_bytes();assert sha(ab)=='2aea2c1af94821f7dc18e3aab52dd12ea73584b8405d090c03dfb14b3e451c28';audit=json.loads(ab);assert audit['source_hashes']['df-cm-ei-2018']=='c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'
 groups=collections.defaultdict(list)
 for x in items:
  assert len(x['evidence'])>=1 and len(x['positions'])==1
  ev=x['evidence'][0]; assert ev['source_id']==x['source_id'] and type(ev['page']) is int
  col=x['source_context']['column'];assert type(col) is int and col in (0,1,2)
  groups[(ev['page'],col)].append(x)
 rows=[]; keys=set()
 for page in audit['page_audit']:
  if page['source_id']!='df-cm-ei-2018':continue
  for col,cell in enumerate(page['columns']):
   key=(page['page'],col);assert key not in keys;keys.add(key); xs=groups.get(key,[]);assert len(xs)==cell['marker_count']
   header=cell['header'];assert all(x['positions'][0]['stage']==header['stage'] and x['positions'][0]['component']==header['component'] and x['positions'][0]['age_group']==header['age_group'] for x in xs)
   rows.append({'page':key[0],'column':col,'field':header['component'],'age_group':header['age_group'],'marker_count':cell['marker_count'],'item_ids':sorted(x['id'] for x in xs)})
 assert set(groups)<=keys and len(rows)==81 and sum(r['marker_count'] for r in rows)==653
 o={'schema':'df-ei-page-column-binding/1','publication':m['id'],'base_manifest_sha256':sha(mb),'audit_sha256':sha(ab),'shard':p['path'],'shard_sha256':p['sha256'],'pdf_sha256':audit['source_hashes']['df-cm-ei-2018'],'pages':len({r['page'] for r in rows}),'columns':len(rows),'objectives':len(items),'rows':rows,'limitations':['Counts come from the pre-existing automated adapter audit, not an independently repeated census.','Only one shard checked; no global absence or duplicate proof.','Matching page, column and header values does not visually verify positions or complete text.','No source receipt, accepted samples, UF or national acceptance.']}
 if OUT.exists():raise SystemExit('output exists')
 OUT.write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'path':str(OUT.relative_to(ROOT)),'sha256':sha(OUT.read_bytes()),'pages':o['pages'],'columns':len(rows),'objectives':len(items)}))
if __name__=='__main__':main()
