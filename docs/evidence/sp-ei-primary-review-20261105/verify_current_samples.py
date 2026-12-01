#!/usr/bin/env python3
import gzip,hashlib,json,sys
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3];sys.path.insert(0,str(R/'pipeline'))
from ingest import evidence_check
sha=lambda b:hashlib.sha256(b).hexdigest()
manifest=(R/'data/bundles/common-base-20261105/snapshot.manifest.json').read_bytes();assert sha(manifest)=='03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
m=json.loads(manifest); draft=Path(__file__).with_name('stratified-draft-v4.json');rows=json.loads(draft.read_bytes())['strata']; ids={'ca:sp-curriculo-eief-isbn:section:'+r['selected_key']:r for r in rows}; found={}; extra_id='ca:sp-curriculo-eief-isbn:section:org:lp:p88:t0:r5:EF12LP19'; extra={}
for part in m['parts']:
 if part['kind']!='items':continue
 b=(R/part['path']).read_bytes();assert sha(b)==part['sha256'];d=gzip.decompress(b);assert sha(d)==part['decoded_sha256']; assert len(d.splitlines())==part['records']
 for line in d.splitlines():
  if b'sp-curriculo-eief-isbn' not in line:continue
  x=json.loads(line)
  if x.get('id')==extra_id: extra=x
  if x.get('id') in ids:assert x['id'] not in found;found[x['id']]=x
assert set(found)==set(ids)
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())=='f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500'
doc=fitz.open(pdf); output=[]
for id,row in ids.items():
 i=found[id]; pages=[{'page':e['page'],'text':doc[e['page']-1].get_text('text',sort=True)} for e in i['evidence']]; extracted={'source_id':i['source_id'],'sha256':sha(pdf.read_bytes()),'pages':pages,'source_text_decoding':[]}
 output.append({'item_id':id,'code':i['code'],'page':row['page'],'draft_text_matches_current':row['text_sha256']==sha(i['text'].encode()),'text_sha256':sha(i['text'].encode()),'current_positions':i['positions'],'current_evidence':i['evidence'],'literal_evidence_check':evidence_check(i,extracted,doc),'selected_contains_wrap_hyphen':row['selected_contains_wrap_hyphen'],'selected_same_page':row['selected_same_page']})
report={'manifest_sha256':sha(manifest),'draft_sha256':sha(draft.read_bytes()),'source_sha256':sha(pdf.read_bytes()),'items':output,'ef_requested_item':extra,'limits':['Literal evidence check is automated and does not attest independent position scope or validate typography.','No review, sample, census or publication installed.']}
with Path(__file__).with_name('current-sample-verification.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2);f.write('\n')
print('verified',len(output),'literal',sum(x['literal_evidence_check'] for x in output),'same_text',sum(x['draft_text_matches_current'] for x in output))
