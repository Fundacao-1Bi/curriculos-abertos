"""Prepare reviewed-candidate text fixes from anchored PDF clips; never mutate the corpus."""
import gzip, hashlib, json, re, unicodedata
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[4]; D=Path(__file__).resolve().parent
B=D/'eca-occurrence-binding-v2.json'; B_SHA='0987faefbbcdb1e2b24e63eec47a11d912beffad6653dc49d828923e0f026ce9'
PDF=R/'data/raw/SC/sc-cb-eief-2019-atual.pdf'; P_SHA='21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c'
SHARD=R/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/items-00053.jsonl.gz'
FIXES=(('fci ','fic'),('fgi ','fig'),('fai ','fia'),('ful ','flu'),('flimes','filmes'),('defni ','defin'),('confiltos','conflitos'),('gráfi ca','gráfica'),('foi s','fios'))
def sha(b): return hashlib.sha256(b).hexdigest()
def normalize(s): return ' '.join(unicodedata.normalize('NFKC',re.sub(r'\u00ad\s*','',s)).split())
def main():
 b=B.read_bytes(); assert sha(b)==B_SHA; binding=json.loads(b); pdf=PDF.read_bytes(); assert sha(pdf)==P_SHA
 compressed=SHARD.read_bytes(); assert sha(compressed)==binding['shard']['sha256']
 decoded=gzip.decompress(compressed); assert sha(decoded)==binding['shard']['decoded_sha256']; assert len(decoded)==binding['shard']['decoded_bytes']
 items={r['id']:r for l in decoded.splitlines() if (r:=json.loads(l)).get('source_id')=='sc-cb-eief-2019-atual'}; doc=fitz.open(stream=pdf,filetype='pdf'); proposals=[]; pending=[]
 for r in binding['bindings']:
  if all(c['excerpt_found_after_soft_hyphen_wrap_removal'] for c in r['clips']): continue
  item=items[r['id']]; evidence=[e for e in item['evidence'] if e.get('page')==r['page'] and e.get('source_id')==binding['source_id']]; assert len(evidence)==1
  e=evidence[0]; assert e['excerpt']==item['text'] and item['code']==r['code']
  clip=doc[r['page']-1].get_text('text',clip=fitz.Rect(e['bbox'])); prefix='('+r['code']+')'; assert clip.lstrip().startswith(prefix)
  printed=normalize(clip.lstrip()[len(prefix):]); previous=normalize(item['text']); proposed=previous; applied=[]
  for old,new in FIXES:
   count=proposed.count(old)
   if count:proposed=proposed.replace(old,new);applied.append({'from':old,'to':new,'count':count})
  row={'id':item['id'],'code':item['code'],'page':r['page'],'bbox':e['bbox'],'previous_text':item['text'],'proposed_text':proposed,'previous_text_sha256':sha(item['text'].encode()),'proposed_text_sha256':sha(proposed.encode()),'native_clip_text':printed,'clip_text_sha256':sha(printed.encode()),'transformations':applied}
  if proposed==printed and applied: proposals.append(row)
  else: pending.append({**row,'reason':'corrected text differs from bbox native clip or has no supported transformation'})
 assert len(proposals)==39 and len(pending)==1
 result={'kind':'source-level-typography-proposal-not-receipt','source_id':binding['source_id'],'publication':binding['publication'],'manifest_sha256':binding['manifest_sha256'],'pdf_sha256':P_SHA,'binding_sha256':B_SHA,'shard_sha256':sha(compressed),'script_sha256':sha(Path(__file__).read_bytes()),'actor_type':'automated','method':'explicit replacements and exact equality with NFKC whitespace/soft-hyphen-wrapping-normalized native PDF bbox','proposals':proposals,'pending':pending,'limitations':['Automated proposals only; visual independent review needed, including ligature glyph order and all 39 clips.','PDF clip extraction and selected replacements are not a general typographic equivalence policy.','No item, evidence, normalized_text, review event, receipt, or publication was changed.','Single-shard binding does not prove national uniqueness, hierarchy, relation preservation or acceptance.']}
 out=D/'typography-proposal.json'
 with out.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
 print(json.dumps({'path':str(out.relative_to(R)),'sha256':sha(out.read_bytes()),'proposals':len(proposals),'pending':len(pending)},ensure_ascii=False))
if __name__=='__main__':main()
