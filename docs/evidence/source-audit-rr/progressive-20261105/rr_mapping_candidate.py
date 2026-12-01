#!/usr/bin/env python3
"""Build a source-bound RR mapping proposal; never modifies the active manifest or gate."""
import hashlib, json, unicodedata
from collections import Counter
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[4]
PDF = ROOT / 'data/raw/RR/rr-dcr-ei-ef.pdf'
ITEMS = ROOT / 'data/manifests/uncoded/rr-ei-organizers-age-v2-items.json'
INVENTORY = ROOT / 'data/manifests/north.json'
OUT = Path(__file__).with_name('rr-mapping-candidate.json')
SHA = 'e95761f67d1733660b9b9bd2acee10707ed07301249c322cbf39fd86a3453112'
ITEM_SHA = '98992856b485be462bac63fdaaf071c8c375d7584f8a01cadab70bedcc60a206'
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def normalized(s): return ' '.join(unicodedata.normalize('NFC', s).split())
def require(condition, msg):
    if not condition: raise ValueError(msg)

require(digest(PDF) == SHA, 'PDF hash changed')
require(digest(ITEMS) == ITEM_SHA, 'item manifest hash changed')
pdf = fitz.open(PDF)
# These are exact physical headers and a separate explanatory section in the same PDF.
rows = [
 ('CORPO, GESTO E MOVIMENTO.', 'Corpo, gestos e movimentos', [34], 23, '3.6.2 CORPO, GESTOS E MOVIMENTOS', 3),
 ('ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO.', 'Escuta, fala, pensamento e imaginação', [61], 25, 'ESCUTA, FALA, PENSAMENTO E IMAGINAÇÃO', 9),
 ('ESPAÇO, TEMPO, QUANTIDADES', 'Espaços, tempos, quantidades, relações e transformações', [45], 26, 'ESPAÇOS, TEMPOS, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES', 6),
 ('ESPAÇOS, TEMPOS, QUANTIDADES', 'Espaços, tempos, quantidades, relações e transformações', [67, 92], 26, 'ESPAÇOS, TEMPOS, QUANTIDADES, RELAÇÕES E TRANSFORMAÇÕES', 16),
]
sources = [s for s in json.loads(INVENTORY.read_text()) if s.get('id') == 'rr-dcr-ei-ef']
require(len(sources) == 1, 'RR source missing or duplicated')
inventory = sources[0]['stage_component_inventory']['EI']
keys = [normalized(value).casefold() for value in inventory]
require(len(keys) == len(set(keys)), 'ambiguous EI inventory')
for _, target, *_ in rows:
    require(sum(normalized(target).casefold() == key for key in keys) == 1, 'target outside EI inventory or ambiguous')
items = json.loads(ITEMS.read_text())['items']
counts = Counter(pos['component'] for item in items if item['kind'] == 'objetivo_aprendizagem' for pos in item['positions'])
result=[]
for raw,target,pages,context_page,context,expected in rows:
    require(counts[raw] == expected, 'unexpected objective count: '+raw)
    for page in pages:
        require('CAMPOS DE EXPERIÊNCIAS – '+raw in normalized(pdf[page-1].get_text()), f'header missing on page {page}')
    require(context in normalized(pdf[context_page-1].get_text()), 'context missing: '+target)
    actual_pages = sorted({pos['position_evidence']['field']['page'] for item in items if item['kind']=='objetivo_aprendizagem' for pos in item['positions'] if pos['component']==raw})
    require(actual_pages == pages, f'unexpected source header page: {raw} {actual_pages}')
    result.append({'source_component_label':raw,'proposed_component':target,'physical_header_pages':pages,'context_page':context_page,'context_text':context,'objective_count':expected})
require(len({r['source_component_label'] for r in result}) == len(result), 'ambiguous source labels')
output={'status':'proposal_only_not_gate_binding','source_id':'rr-dcr-ei-ef','source_sha256':SHA,'item_manifest_sha256':ITEM_SHA,'inventory_sha256':digest(INVENTORY),'policy':'Exact source labels only; no code-derived inference or automatic fuzzy matching. Context and headers are separate locations; the source does not explicitly state an alias relation. Documentary reconciliation and sample binding remain pending.','rows':result}
OUT.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n')
print(OUT, digest(OUT))
