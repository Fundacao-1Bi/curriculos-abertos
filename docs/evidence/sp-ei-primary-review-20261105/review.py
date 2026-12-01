#!/usr/bin/env python3
import hashlib,json,re
from pathlib import Path
import fitz
root=Path(__file__).resolve().parents[3]
pdf=root/'data/raw/SP/sp-curriculo-eief-isbn.pdf'
digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
assert digest=='f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500'
doc=fitz.open(pdf)
rx=re.compile(r'\bEI[0O][123](?:EO|CG|TS|EF|ET)\d\d\b')
pages=[]
for page in range(31,55):
 text=doc[page-1].get_text()
 pages.append({'page':page,'codes':rx.findall(text),'rights_headings':text.count('Direitos de Aprendizagem e Desenvolvimento')})
out={'source_sha256':digest,'physical_pages':[31,54],'method':'automated primary native text regex inspection; field and rights structure reviewed separately','pages':pages,'code_occurrences':sum(len(p['codes']) for p in pages),'rights_heading_count':sum(p['rights_headings'] for p in pages),'limits':['Regex counts code occurrences, not full texts, semantic scope, geometry or exhaustive uncoded learning.','Rights under each field must remain as localized context; no item removal or progressive census issued.','No independent visual review, stratified sample, or candidate integration.']}
path=Path(__file__).with_name('native-page-inventory.json')
with path.open('x') as f: json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print(out['code_occurrences'],out['rights_heading_count'])
