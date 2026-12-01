#!/usr/bin/env python3
"""Second, source-level check of RR organizer headings; no ECA or active edits."""
import hashlib, json, re
from pathlib import Path
import fitz

here = Path(__file__).resolve().parent
root = Path(__file__).resolve().parents[4]
pdf_path = root/'data/raw/RR/rr-dcr-ei-ef.pdf'
proposal_path = here/'rr-mapping-candidate.json'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
assert sha(pdf_path) == 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
assert sha(proposal_path) == '29ab96887163764470b058d5ad4e53415c8877e57c403a1add2b997cfc318e5c'
pdf = fitz.open(pdf_path)
def flat(page): return ' '.join(pdf[page-1].get_text().split())
# Complete physical organizer sequence, not derived from curricular codes.
expected = [
 (29,'O EU, O OUTRO E O NÓS'),(34,'CORPO, GESTO E MOVIMENTO.'),(36,'TRAÇOS, SONS, CORES E FORMAS'),(39,'ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO'),(45,'ESPAÇO, TEMPO, QUANTIDADES'),
 (49,'O EU, O OUTRO E O NÓS'),(54,'CORPO, GESTOS E MOVIMENTOS'),(58,'TRAÇOS, SONS, CORES E FORMAS'),(61,'ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO.'),(67,'ESPAÇOS, TEMPOS, QUANTIDADES'),
 (73,'O EU, O OUTRO E O NÓS'),(78,'CORPO, GESTOS E MOVIMENTOS'),(82,'TRAÇOS, SONS, CORES E FORMAS'),(85,'ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO'),(92,'ESPAÇOS, TEMPOS, QUANTIDADES')]
for i,(page,label) in enumerate(expected):
 text=flat(page)
 assert f'{i//5+1}º GRUPO' in text, (page,'age group')
 assert 'CAMPOS DE EXPERIÊNCIAS – '+label+' Direitos de Aprendizagem' in text, (page,'header')
contexts = [(23,'3.6.2 CORPO, GESTOS E MOVIMENTOS'),(25,'3.6.4 ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO'),(26,'3.6.5 ESPAÇOS, TEMPO, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES'),(26,'campo de experiências ESPAÇOS, TEMPOS, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES')]
for page, phrase in contexts: assert phrase in flat(page),(page,phrase)
# Confirm that each explanatory phrase belongs to its field, not an adjacent one.
assert '3.6.3 TRAÇOS, SONS, CORES E FORMAS' in flat(24)
assert flat(26).find(contexts[3][1]) > flat(26).find(contexts[2][1])
assert '3.6.4' not in flat(26) and '3.6.3' not in flat(25) and '3.6.5' not in flat(25)
assert '3.7 ORGANIZADOR CURRICULAR' in flat(27)
# Fail if the four reviewed source spellings or page lists have been silently changed.
proposal=json.loads(proposal_path.read_text())
want={label:[page for page,l in expected if l==label] for label in ['CORPO, GESTO E MOVIMENTO.','ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO.','ESPAÇO, TEMPO, QUANTIDADES','ESPAÇOS, TEMPOS, QUANTIDADES']}
assert {r['source_component_label']:r['physical_header_pages'] for r in proposal['rows']}==want
targets = {
 'CORPO, GESTO E MOVIMENTO.':'Corpo, gestos e movimentos',
 'ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO.':'Escuta, fala, pensamento e imaginação',
 'ESPAÇO, TEMPO, QUANTIDADES':'Espaços, tempos, quantidades, relações e transformações',
 'ESPAÇOS, TEMPOS, QUANTIDADES':'Espaços, tempos, quantidades, relações e transformações',
}
assert {r['source_component_label']:r['proposed_component'] for r in proposal['rows']} == targets
result={'review_type':'source_structural_check_same_agent_not_independent_human','pdf_sha256':sha(pdf_path),'proposal_sha256':sha(proposal_path),'sequence':[{'page':p,'label':s,'age_group':i//5+1} for i,(p,s) in enumerate(expected)],'contexts':[{'page':p,'text':s} for p,s in contexts], 'result':'all_15_exact_headers_and_4_contexts_verified','section_boundaries':'3.6.2 on page 23; 3.6.3 on 24; 3.6.4 on 25; 3.6.5 and full field phrase on 26; organizer 3.7 on 27', 'limitations':'Structured placement and narrative support a source-scoped documentary judgment; the source does not explicitly declare aliases. This check does not validate ECA sample binding or full coverage.'}
out=here/'rr-header-review.json';out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(sha(out),out)
