#!/usr/bin/env python3
"""Bind prior independent MS EI census to two fixed artifacts; no publication writes."""
from pathlib import Path
from collections import defaultdict, Counter
import gzip, hashlib, json, re, unicodedata
import fitz

ROOT=Path(__file__).resolve().parents[4]
JOB=ROOT/'docs/evidence/source-audit-ms-ei/progressive-20261105'
BUNDLE=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
INPUTS={
 'bundle': (BUNDLE,'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'pdf': (ROOT/'data/raw/MS/ms-cr-eief-v110.pdf','176d738032cba747e02e1ce2c73bb1a7e8d2d0e1d7f875340a2215e599e37271'),
 'adapter':(ROOT/'data/manifests/uncoded/ms-ei-table-items.json','cba49c66cbf07530b5083f7fa7cb039e5cec9fcfc6413de1aee33f44ad367af3'),
}
for key,name,digest in [('census','independent-native-column-census.json','9f674fa88b065058dd917e409cfdf43a4cb1039b1d5cbbd059a1d7ab29bea493'),('tables','independent-primary-table-inventory.json','676eae8e1ca44b99fa805dccd68ee282908e40a50aab0a208e2d73ba59f82e8d'),('history','extraction-and-lineage-verification.json','8ddbadb2deae9608bcb5eb051cc0a938cd4ff1959522bf49146cb20e22c3d810'),('peer','independent-column-verification.json','6d27d49cbbed00ebde11505b7e313d5215cb3870a03ec917a17c0fffda021bdf')]:
 p=ROOT/'docs/evidence/source-audit-ms-ei'/name
 INPUTS[key]=(p,digest)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def read_input():
 result={}; pins={}
 for k,(p,expected) in INPUTS.items():
  data=p.read_bytes();digest=sha(data)
  if expected and digest!=expected:raise ValueError(f'{k}: hash mismatch')
  pins[k]={'path':str(p.relative_to(ROOT)),'sha256':digest}
  result[k]=data
 return result,pins

def compact(s):return re.sub(r'\s+','',unicodedata.normalize('NFC',s or ''))
def text_norm(s):return ' '.join(unicodedata.normalize('NFC',s or '').split())
def main():
 raw,pins=read_input();manifest=json.loads(raw['bundle']); census=json.loads(raw['census']);tables=json.loads(raw['tables']);history=json.loads(raw['history']);peer=json.loads(raw['peer']);adapter=json.loads(raw['adapter']); sid='ms-cr-eief-v110'
 if any(x.get('source_id')!=sid or x.get('artifact_sha256')!=pins['pdf']['sha256'] for x in [census,tables,history,peer,adapter]):raise ValueError('source identity mismatch')
 if peer.get('failures')!=[] or peer.get('independent_code_body_units')!=162:raise ValueError('prior peer result mismatch')
 path=next(x for x in manifest['parts'] if x['path'].endswith('/items-00029.jsonl.gz') and x['kind']=='items');encoded=(ROOT/path['path']).read_bytes(); decoded=gzip.decompress(encoded)
 if sha(encoded)!=path['sha256'] or sha(decoded)!=path['decoded_sha256'] or len(encoded)!=path['bytes'] or len(decoded)!=path['decoded_bytes']:raise ValueError('part identity mismatch')
 records=[json.loads(line) for line in decoded.splitlines()]
 if len(records)!=path['records']:raise ValueError('part count mismatch')
 ms=[x for x in records if x.get('source_id')==sid]; index=defaultdict(list)
 for x in ms:
  if x.get('kind')=='objetivo_aprendizagem':index[(compact(x.get('code')),x.get('text'))].append(x)
 objs=census['objectives']; pages={x['page']:x for x in tables['pages']}
 if len(objs)!=162 or len(pages)!=15:raise ValueError('census scope changed')
 doc=fitz.open(stream=raw['pdf'],filetype='pdf'); outputs=[];used=set(); grouped=defaultdict(list)
 for obj in objs:
  match=index[(compact(obj['code']),obj['text'])]
  if len(match)!=1:raise ValueError(f"ambiguous code/text {obj['code']}")
  item=match[0]; page=obj['page'];meta=pages[page]
  if item['id'] in used or not any(e.get('source_id')==sid and e.get('page')==page for e in item.get('evidence',[])):raise ValueError('duplicate item or locator mismatch')
  used.add(item['id']);pos=item.get('positions',[])
  code=doc[page-1].get_text('text',clip=fitz.Rect(obj['code_bbox']))
  lines=[doc[page-1].get_text('text',clip=fitz.Rect(line['bbox'])) for line in obj['lines']]
  if compact(obj['code']) not in compact(code) or [text_norm(v) for v in lines]!=[text_norm(l['text']) for l in obj['lines']]:raise ValueError(f'primary native clip mismatch {obj["code"]}')
  if text_norm(' '.join(lines))!=text_norm(obj['text']):raise ValueError('native objective body mismatch')
  field=meta['field_heading']['excerpt'];age=meta['age_header']
  if age!=obj['age_group']:raise ValueError('age header mismatch')
  row={'item_id':item['id'],'printed_code':obj['code'],'stored_code':item.get('code'),'page':page,'text_sha256':sha(item['text'].encode()),'field_heading':field,'age_header':age,'age_in_eca':[p.get('age_group') for p in pos], 'component_in_eca':[p.get('component') for p in pos], 'code_bbox':obj['code_bbox'],'text_line_bboxes':[l['bbox'] for l in obj['lines']]}
  grouped[(field,age)].append(row);outputs.append(row)
 if len(grouped)!=15 or set(pages)!=set(x['page'] for x in outputs):raise ValueError('strata mismatch')
 old=[]
 for mapping in history['record_supersessions']:
  src=next((x for x in ms if x['id']==mapping['superseded_record_id']),None); dst=next((x for x in ms if x['id']==mapping['replacement_record_id']),None)
  if not src or not dst or src['text']!=dst['text'] or dst['id'] not in used:raise ValueError('historical supersession binding mismatch')
  old.append({'existing_partial_id':src['id'],'existing_partial_code':src.get('code'),'full_id':dst['id'],'full_code':dst.get('code'),'text_sha256':sha(src['text'].encode()),'partial_evidence_pages':[e.get('page') for e in src.get('evidence',[])],'full_evidence_pages':[e.get('page') for e in dst.get('evidence',[])]})
 if len(old)!=42 or len({x['existing_partial_id'] for x in old})!=42:raise ValueError('legacy count mismatch')
 selected=[sorted(v,key=lambda x:(x['page'],compact(x['printed_code'])))[0] for _,v in sorted(grouped.items())]
 report={'script_sha256':sha(Path(__file__).read_bytes()),'publication':manifest['id'],'inputs':pins,'item_shard':{'path':path['path'],'sha256':path['sha256'],'decoded_sha256':path['decoded_sha256'],'records':len(records)},'source_id':sid,'method':'Full 162 independently inventoried objectives matched by printed code modulo whitespace and exact canonical text, with native PDF line/code clips, unique ID and page evidence; one deterministic proposal per 15 field/age strata. Automated verification; not a visual or pedagogical review.','census_count':len(objs),'matched':len(outputs),'distinct_ids':len(used),'strata':len(grouped),'legacy_partial_records':len(old),'eca_objective_count':sum(x.get('kind')=='objetivo_aprendizagem' for x in ms),'age_null_count':sum(not any(x for x in y['age_in_eca']) for y in outputs),'sample_drafts':selected,'all_bindings':outputs,'historical_supersession_pairs':old,'limits':['Code matching ignores whitespace only; no other normalization or fuzzy matching.','Age header from prior independent table inventory; positions in ECA are not upgraded by this report.','Only one ECA shard examined; no global duplicate, relation, parent or preservation proof.','Historical supersessions are proposals: relation references and context must be reconciled before any removal.','Census is previously generated and independently attributed; no claim of new blind census, whole-source, state readiness, or beta acceptance.']}
 out=JOB/'eca-census-sample-binding-v2.json'
 if out.exists():raise FileExistsError(out)
 out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'path':str(out.relative_to(ROOT)),'sha256':sha(out.read_bytes()),'matched':len(outputs),'strata':len(grouped),'old':len(old),'age_null':report['age_null_count']}))
if __name__=='__main__':main()
