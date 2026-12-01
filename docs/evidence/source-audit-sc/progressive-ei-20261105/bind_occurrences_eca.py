"""Bind SC printed-code occurrences to one immutable ECA shard; no corpus mutation."""
import collections, gzip, hashlib, json, unicodedata, re
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[4]
D=R/'docs/evidence/source-audit-sc/progressive-ei-20261105'
M=R/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF=R/'data/raw/SC/sc-cb-eief-2019-atual.pdf'
MAN='b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
INVENTORY='f57ed4af8624f510cbc24298bffee5c3d12db378e0d05d2735f0c76c7ef511ca'
SOURCE='sc-cb-eief-2019-atual'
def digest(b): return hashlib.sha256(b).hexdigest()
def norm(s): return ' '.join(unicodedata.normalize('NFKC',s).split())
def wrapnorm(s): return norm(re.sub(r'\u00ad\s*', '', s))
def main():
 mbytes=M.read_bytes(); assert digest(mbytes)==MAN; m=json.loads(mbytes)
 raw=(D/'code-occurrences.json').read_bytes(); assert digest(raw)==INVENTORY; inv=json.loads(raw)
 pdf=PDF.read_bytes(); assert digest(pdf)==inv['artifact_sha256']; assert inv['source_id']==SOURCE
 parts=[p for p in m['parts'] if p['path'].endswith('/items-00053.jsonl.gz') and p['kind']=='items']; assert len(parts)==1
 part=parts[0]; data=(R/part['path']).read_bytes(); assert digest(data)==part['sha256'] and len(data)==part['bytes']
 dec=gzip.decompress(data); assert digest(dec)==part['decoded_sha256'] and len(dec)==part['decoded_bytes']
 items=[json.loads(l) for l in dec.splitlines()]; assert len(items)==part['records']
 target=[i for i in items if i.get('source_id')==SOURCE and i.get('kind')=='objetivo_aprendizagem' and any(p.get('stage')=='EI' for p in i.get('positions',[]))]
 ids=[i['id'] for i in target]; assert len(set(ids))==len(ids)
 bykey=collections.defaultdict(list)
 for i in target:
  for p in {e.get('page') for e in i.get('evidence',[]) if e.get('source_id')==SOURCE}:
   bykey[(i.get('code'),p)].append(i)
 source=collections.Counter((r['printed_code'],r['physical_page']) for key in ('appendix_a','appendix_b') for r in inv[key]['rows'])
 candidate=collections.Counter({k:len(v) for k,v in bykey.items()})
 doc=fitz.open(stream=pdf,filetype='pdf'); rows=[]
 for k in sorted(source.keys()|candidate.keys(),key=lambda v:(v[1],str(v[0]))):
  for i in bykey.get(k,[]):
   matching=[e for e in i['evidence'] if e.get('source_id')==SOURCE and e.get('page')==k[1]]
   clips=[]
   for e in matching:
    bbox=e.get('bbox'); clip=doc[k[1]-1].get_text('text',clip=fitz.Rect(bbox)) if isinstance(bbox,list) and len(bbox)==4 else ''
    clips.append({'bbox':bbox,'excerpt_found_normalized': bool(e.get('excerpt')) and norm(e['excerpt']) in norm(clip), 'excerpt_found_after_soft_hyphen_wrap_removal': bool(e.get('excerpt')) and wrapnorm(e['excerpt']) in wrapnorm(clip), 'text_sha256':digest(i['text'].encode()),'excerpt_sha256':digest(e.get('excerpt','').encode())})
   rows.append({'code':k[0],'page':k[1],'id':i['id'],'positions':i['positions'],'clips':clips})
 result={'source_id':SOURCE,'publication':m['id'],'manifest_sha256':MAN,'pdf_sha256':digest(pdf),'inventory_sha256':INVENTORY,'shard':part,'source_occurrences':sum(source.values()),'candidate_target_items_in_shard':len(target),'candidate_code_page_occurrences':sum(candidate.values()),'source_minus_candidate':[{'code':k[0],'page':k[1],'count':v} for k,v in (source-candidate).items()],'candidate_minus_source':[{'code':k[0],'page':k[1],'count':v} for k,v in (candidate-source).items()],'bindings':rows,'limitations':['Single shard only; does not establish global uniqueness or complete source coverage.','Code and page coincidence does not prove same printed occurrence when multiple matches share a page.','Normalized textual containment in a bbox is automated; negative results may be extraction or bbox errors and require inspection. Soft-hyphen wrapping removal is separately reported and is not literal.','Codes and evidence do not prove full text, position, validity or pedagogical equivalence.']}
 out=D/'eca-occurrence-binding-v2.json'; out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8') if not out.exists() else (_ for _ in ()).throw(FileExistsError(out))
 print(json.dumps({'path':str(out.relative_to(R)),'sha256':digest(out.read_bytes()),'source':sum(source.values()),'items':len(target),'candidate':sum(candidate.values()),'source_missing':len(result['source_minus_candidate']),'candidate_extra':len(result['candidate_minus_source']),'failed_clips':sum(not c['excerpt_found_normalized'] for x in rows for c in x['clips']),'failed_after_soft_hyphen_wrap':sum(not c['excerpt_found_after_soft_hyphen_wrap_removal'] for x in rows for c in x['clips'])},ensure_ascii=False))
if __name__=='__main__': main()
