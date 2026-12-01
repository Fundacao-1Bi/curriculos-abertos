#!/usr/bin/env python3
"""Compare previously independent PR EI bullet text with pinned adapter."""
from pathlib import Path
import hashlib,json,re,unicodedata
ROOT=Path(__file__).resolve().parents[4]
def read(path,expected):
 b=(ROOT/path).read_bytes();assert hashlib.sha256(b).hexdigest()==expected;return json.loads(b)
census=read('docs/evidence/source-audit-pr/pr-independent-denominator.json','ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7')
adapter=read('data/manifests/uncoded/pr-items.json','55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00'); lookup={x['id']:x for x in adapter};assert len(lookup)==len(adapter)
def norm(value):return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',value).replace('\u00ad','')).strip().lstrip('●• ').strip()
rows=[e for e in census['expected_entries'] if e.get('header','').startswith('ORGANIZADOR CURRICULAR')];assert len(rows)==1936 and len({e['id'] for e in rows})==1936
not_equal=[e['id'] for e in rows if e['id'] not in lookup or norm(e['raw_text'])!=norm(lookup[e['id']]['text'])]
result={'source_id':census['source_id'],'source_sha256':census['artifact_sha256'],'census_sha256':'ceaf13508e4b77fae07bc816a0fab93719b39196408bbe708d38433aec1b52a7','adapter_sha256':'55ead34e8c38e912c5eba83549c7fd92765375cdfb5efe0566d0f94af4c1ae00','method':'NFKC, remove soft hyphen, collapse whitespace, remove initial bullet only; compare entire text','census_ei_items':len(rows),'equal_normalized':len(rows)-len(not_equal),'not_equal':not_equal,'limitations':['Uses pre-existing automated census; no new extraction or visual review.','Normalization may hide Unicode/whitespace distinctions; not exact byte-literal equality.','Does not independently establish denominator completeness, positions, global IDs, relations or acceptance.']}
out=ROOT/'docs/evidence/source-audit-pr/progressive-ei-20261105/census-text-binding.json'
with out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2);f.write('\n')
print(json.dumps({'census_ei_items':len(rows),'equal_normalized':result['equal_normalized']}))
