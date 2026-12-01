#!/usr/bin/env python3
"""Prepare a non-ingestible p.86 annotation, preserving the printed source.

Reads the fixed ECA shard and two pinned original PDFs; no bundle is changed.
"""
import copy
import gzip
import hashlib
import json
from pathlib import Path
import fitz
import jsonschema

ROOT = Path(__file__).resolve().parents[3]
BASE = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
AL = 'data/raw/AL/al-recal-ei-2019.pdf'
AL_SHA = '2725a4d1ec2f423bbc8770d41316dee27047bd61797324fc881e1025cbd2ec11'
BR = 'data/raw/BR/br-bncc-2018.pdf'
BR_SHA = '81cd44ba5444ff1e8ff7b82d83512a49de9ce54efa72c4d285a452d3321128a4'
ITEM = 'ca:al-recal-ei-2019:0bbb065b800aa9172f5d'
NOTE = ('Na página 86, o código e texto EI02EO04 são impressos nas duas últimas colunas. '
        'A terceira coluna do organizador iniciado na página 83 corresponde a crianças pequenas, '
        'mas a convenção do código impresso indica crianças bem pequenas. A BNCC apresenta '
        'EI03EO04 com outra redação na coluna de crianças pequenas (página física 47). '
        'Mantêm-se o código e texto impressos; a discrepância e a posição requerem revisão documental.')


def sha(b): return hashlib.sha256(b).hexdigest()
def checked(path, expected):
    data = (ROOT / path).read_bytes()
    if sha(data) != expected: raise ValueError(f'hash incorreto: {path}')
    return data

def make_postimage(item):
    if (item.get('id') != ITEM or item.get('source_id') != 'al-recal-ei-2019'
            or item.get('code') != 'EI02EO04' or item.get('editorial_note') is not None
            or item.get('source_context', {}).get('source_column_index') != 2
            or len(item.get('evidence', [])) != 1 or item['evidence'][0].get('page') != 86
            or item.get('text') != 'Comunicar- se com os colegas e os adultos, buscando compreendê- los e fazendo-se compreender.'):
        raise ValueError('pré-imagem incompatível')
    out = copy.deepcopy(item)
    position = out['positions'][0]
    if (len(out['positions']) != 1 or position.get('age_group') != 'Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)'
            or position.get('position_origin') != 'documented_source_code_rule'
            or position.get('position_rule_id') != 'al-ei-national-code-convention'):
        raise ValueError('pré-imagem de posição incompatível')
    out['editorial_note'] = NOTE
    position['age_group'] = None
    position['position_origin'] = 'unresolved_documentary_conflict'
    position['position_note'] = ('Faixa etária não atribuída: o código e a redação impressos repetem EI02, '
        'enquanto a terceira coluna do organizador está identificada para crianças pequenas. '
        'A evidência e a regra de códigos originais foram preservadas para revisão.')
    return out

def prepare():
    m = json.loads(checked(BASE, BASE_SHA))
    checked(AL, AL_SHA); checked(BR, BR_SHA)
    al = fitz.open(ROOT / AL); br = fitz.open(ROOT / BR)
    first = al[82].get_text(); page = al[85].get_text(); national = br[46].get_text()
    if ('CRIANÇAS PEQUENAS' not in first or page.count('(EI02EO04)') != 2
            or 'EI03EO04' in page or '(EI02EO04)' not in national or '(EI03EO04)' not in national
            or 'Comunicar suas ideias e' not in national):
        raise ValueError('texto das páginas diverge do diagnóstico')
    part = next(p for p in m['parts'] if p['path'].endswith('/items-00004.jsonl.gz'))
    raw = checked(part['path'], part['sha256']); decoded = gzip.decompress(raw)
    if sha(decoded) != part['decoded_sha256']: raise ValueError('hash descomprimido divergente')
    rows = [json.loads(line) for line in decoded.splitlines()]
    if len(rows) != part['records']: raise ValueError('contagem da parte divergente')
    found = [x for x in rows if x.get('id') == ITEM]
    if len(found) != 1: raise ValueError('item ausente ou duplicado na parte')
    before = found[0]; after = make_postimage(before)
    schema = json.loads(checked(m['schema_path'], m['schema_sha256']))
    jsonschema.Draft202012Validator({'$defs': schema['$defs'], '$ref': '#/$defs/Learning'}).validate(after)
    return {'schema':'al-p86-risk-annotation-draft-v1', 'ingestible':False, 'base_manifest_sha256':BASE_SHA,
            'part':part['path'], 'part_sha256':part['sha256'], 'source_pdf_sha256':AL_SHA,
            'bncc_pdf_sha256':BR_SHA, 'schema_sha256':m['schema_sha256'],
            'producer_sha256':sha(Path(__file__).read_bytes()),
            'source_pages_physical':[83,86], 'bncc_page_physical':47,
            'item_id':ITEM, 'changed_fields':['editorial_note', 'positions[0].age_group', 'positions[0].position_origin', 'positions[0].position_note'], 'before':before, 'after':after,
            'limitations':['Anotação automatizada não resolve qual redação ou posição é pretendida pela autoridade estadual.',
              'Não prova errata, vigência, cobertura, relações globais, recibo, sucessor ou integração.',
              'A faixa etária fica desconhecida na proposta; o comportamento de filtros e gates em sucessor real não foi comprovado.',
              'Risco crítico de posição permanece pendente de adjudicação, revisão e integração.']}

if __name__ == '__main__':
    print(json.dumps(prepare(), ensure_ascii=False, indent=2, sort_keys=True))
