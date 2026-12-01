#!/usr/bin/env python3
"""MT EI page 43: local header and literal-national-reference draft, no ingestion."""
import copy, gzip, hashlib, json, sys
from pathlib import Path
import fitz
from jsonschema import Draft202012Validator

ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'pipeline'))
import ingest
from prepare_six_item_delta import read_part, MANIFEST, BASE_SHA, SOURCE, PDF_SHA

DRAFT_SHA='879cd06f6a28d12e38eb8cafcc471fc6a6a77bda19bddfdf87496fc3f2ab9918'
INVENTORY_SHA='b7fd01201841632e19b4fceb17c58dd385d637290ebb05cd2ca7dd5a8533e69f'
PDF=ROOT/'data/raw/MT/mt-drc-ei-primario-2018.pdf'
AGE={
 '02':('Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)',[241,225,385,246]),
 '03':('Crianças pequenas (4 anos a 5 anos e 11 meses)',[409,225,519,246]),
}
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def run():
    mb=MANIFEST.read_bytes();db=(HERE/'page43-six-items-draft.json').read_bytes();ib=(HERE/'global-reference-inventory-20261105.json').read_bytes();pdf=PDF.read_bytes()
    if (sha(mb),sha(db),sha(ib),sha(pdf))!=(BASE_SHA,DRAFT_SHA,INVENTORY_SHA,PDF_SHA):raise ValueError('pin mismatch')
    m=json.loads(mb);d=json.loads(db);inv=json.loads(ib)
    if inv['manifest_sha256']!=BASE_SHA or inv['draft_sha256']!=DRAFT_SHA or inv['hits'] or len(inv['parts'])!=75:raise ValueError('global inventory mismatch')
    document=fitz.open(stream=pdf,filetype='pdf');page=document[42]
    for age,box in AGE.values():
        actual=' '.join(page.get_text('text',clip=fitz.Rect(box)).split())
        if actual!=age:raise ValueError('printed header mismatch')
    additions=copy.deepcopy(d['additions'])
    for i in additions:
        code=i['code'];age,box=AGE[code[2:4]];p=i['positions'][0]
        p.update(age_group=age,position_origin='explicit_printed_table_header',position_note='Faixa e campo conferidos no cabeçalho impresso da tabela; vínculo hierárquico permanece pendente.',position_evidence={'source_id':SOURCE,'page':43,'printed_page':'41','section':'Tabela 1, cabeçalho de faixa etária','excerpt':age,'bbox':box})
    parts={Path(p['path']).name:p for p in m['parts'] if p['kind']=='items'}
    national=read_part(parts['items-00008.jsonl.gz'])+read_part(parts['items-00009.jsonl.gz'])
    national=[i for i in national if i.get('id') in {x['target_item_id'] for x in d['proposed_national_references']}]
    if len(national)!=6:raise ValueError('national targets mismatch')
    sources=[s for s in m['sources'] if s['id'] in (SOURCE,'br-bncc-2018')]
    relations=[r for r in ingest.relations_for(additions+national,sources) if r.get('rule_id')=='literal-national-code']
    if len(relations)!=6 or {r['id'] for r in relations}!=set(inv['proposed_relation_ids']):raise ValueError('reference relation mismatch')
    schema=json.loads((ROOT/'data/schema/1.1.0.json').read_bytes())
    for definition,rows in [('Learning',additions),('Relation',relations)]:
        validator=Draft202012Validator({'$ref':'#/$defs/'+definition,'$defs':schema['$defs']})
        for row in rows:validator.validate(row)
    return {'schema':'mt-ei-page43-additions-draft/2','base_manifest_sha256':BASE_SHA,'v1_sha256':DRAFT_SHA,'global_inventory_sha256':INVENTORY_SHA,'pdf_sha256':PDF_SHA,'status':'draft_not_ingestible','additions':additions,'national_references':relations,'limitations':['Parent/posição global, proveniência da fonte e semântica das relações precisam de revisão independente e validação no sucessor.','Busca global cobre apenas chaves e valores string de itens/relações do bundle fixado; outros bundles, bancos e metadados não foram examinados.','Não comprova preservação fora do alvo, SourceWhole ou aceite progressivo.']}
if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False,sort_keys=True,indent=2))
