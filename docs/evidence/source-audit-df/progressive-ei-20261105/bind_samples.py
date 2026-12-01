#!/usr/bin/env python3
"""Bind historical DF EI samples to one immutable shard; no publication writes."""
import collections, gzip, hashlib, json, re, unicodedata
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[4]
MANIFEST='data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
MANIFEST_SHA='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
SAMPLES='docs/evidence/source-audit-central-south/df-sample-selection.json'
PDF='data/raw/DF/df-cm-ei-2018.pdf'
PDF_SHA='c87949b1e196a909301abeab92b816a8f8322675e3c79ea61749a71793ee2e4a'
OUT=ROOT/'docs/evidence/source-audit-df/progressive-ei-20261105/sample-binding.json'
def digest(b): return hashlib.sha256(b).hexdigest()
def normalize(s): return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',s).replace('\u00ad','')).strip()
def main():
 mb=(ROOT/MANIFEST).read_bytes(); assert digest(mb)==MANIFEST_SHA
 manifest=json.loads(mb); source=next(x for x in manifest['sources'] if x['id']=='df-cm-ei-2018'); assert source['sha256']==PDF_SHA and source['local_path']==PDF
 pb=(ROOT/PDF).read_bytes();assert digest(pb)==PDF_SHA
 sb=(ROOT/SAMPLES).read_bytes(); assert digest(sb)=='0c0c9bec7c829dcee7efe66443e27d0f2094f341e9210af98222ddc0420a693c'; samples=[x for x in json.loads(sb)['samples'] if x['source_id']==source['id']]; assert len(samples)==45
 part=next(x for x in manifest['parts'] if x['path'].endswith('/items-00012.jsonl.gz') and x['kind']=='items')
 compressed=(ROOT/part['path']).read_bytes();assert len(compressed)==part['bytes'] and digest(compressed)==part['sha256']; decoded=gzip.decompress(compressed);assert len(decoded)==part['decoded_bytes'] and digest(decoded)==part['decoded_sha256']
 lines=decoded.splitlines();assert len(lines)==part['records']; items=[x for line in lines if (x:=json.loads(line)).get('source_id')==source['id'] and x.get('kind')=='objetivo_aprendizagem']; assert len({x['id'] for x in items})==len(items)
 doc=fitz.open(stream=pb,filetype='pdf'); rows=[]; strata=collections.Counter()
 for sample in samples:
  found=[item for item in items if item.get('text')==sample['text'] and any(e.get('page')==sample['page'] and e.get('locator')==sample['locator'] for e in item.get('evidence',[]))];assert len(found)==1
  item=found[0];assert item['positions']==sample['positions'] and item['code'] is None and item['uf']=='DF'
  evidence=[e for e in item['evidence'] if e.get('page')==sample['page'] and e.get('locator')==sample['locator']];assert len(evidence)==1
  ev=evidence[0]; assert ev['source_id']==source['id'] and len(ev['bbox'])==4 and ev['excerpt']==item['text']
  page=doc[ev['page']-1]; rotation=page.rotation
  if rotation: page.remove_rotation()
  clipped=page.get_text('text',clip=fitz.Rect(ev['bbox'])); assert normalize(item['text']) in normalize(clipped)
  position=item['positions'][0]; key=(position['component'],position['age_group']);strata[key]+=1
  rows.append({'item_id':item['id'],'source_id':source['id'],'code':None,'text_sha256':digest(item['text'].encode()),'positions':item['positions'],'evidence':ev,'page_rotation_removed':rotation,'pdf_clip_text_normalized':True,'status':'draft_not_accepted'})
 assert len({x['item_id'] for x in rows})==45 and len(strata)==15 and set(strata.values())=={3}
 report={'schema':'df-ei-historical-sample-binding/1','publication':manifest['id'],'manifest_sha256':MANIFEST_SHA,'source_id':source['id'],'source_sha256':PDF_SHA,'pdf':PDF,'historical_samples_sha256':digest(sb),'shard':part['path'],'shard_sha256':part['sha256'],'shard_decoded_sha256':part['decoded_sha256'],'shard_record_count':len(lines),'df_ei_learning_count_in_shard':len(items),'sample_count':len(rows),'strata_count':len(strata),'samples_per_stratum':3,'method':'Match text/page/locator and full positions; compare clip after page.remove_rotation using NFKC, whitespace and soft-hyphen normalization. Automated, not literal bytes.','limitations':['Historical selection is not a new independent census.','Only one shard was checked; global uniqueness and completeness are not established.','Text clipping does not verify the field or age heading visually, pedagogy, official applicability, relations, or national acceptance.','Samples are proposed drafts; no manifest or publication was changed.'],'samples':rows}
 if OUT.exists(): raise SystemExit('output exists; preserve immutable report')
 OUT.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
 print(json.dumps({'path':str(OUT.relative_to(ROOT)),'sha256':digest(OUT.read_bytes()),'samples':len(rows),'strata':len(strata),'learning_items_in_shard':len(items)}))
if __name__=='__main__': main()
