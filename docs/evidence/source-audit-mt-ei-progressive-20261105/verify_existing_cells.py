#!/usr/bin/env python3
"""Check MT coded item text against its pinned PDF clips; no mutation of source data."""
import gzip, hashlib, json, sys, unicodedata
from pathlib import Path
import fitz
ROOT=Path(__file__).resolve().parents[3]
HERE=Path(__file__).resolve().parent
MANIFEST=ROOT/'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
PDF=ROOT/'data/raw/MT/mt-drc-ei-primario-2018.pdf'
COMPARISON=HERE/'candidate-code-comparison.json'
PINS={MANIFEST:'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952',PDF:'2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c',COMPARISON:'b8d90331cd93c0dba45d9816392ce6a60fa6fd44d5576156921132254bae4690'}
SOURCE='mt-drc-ei-primario-2018'
def sha(data):return hashlib.sha256(data).hexdigest()
def norm(s):return ' '.join(unicodedata.normalize('NFC',s).split())
def check(item,clip_texts):
    ev=item['evidence']; code=item['code']; text=item['text']
    if not isinstance(text,str) or not text or len(ev)!=len(clip_texts):raise ValueError('missing text/evidence')
    if any(e.get('source_id')!=SOURCE for e in ev):raise ValueError('wrong evidence source')
    if item.get('cross_page_continuation'):
        if len(ev)!=2 or ev[0].get('evidence_role')!='code_locator' or ev[1]['page']!=ev[0]['page']+1:raise ValueError('invalid continuation')
        if norm(clip_texts[0])!=f'({code})' or norm(clip_texts[1])!=norm(text) or norm(ev[1]['excerpt'])!=norm(text):raise ValueError('continuation mismatch')
        return 'cross_page'
    if len(ev)!=1 or norm(clip_texts[0])!=f'({code}) {norm(text)}' or norm(ev[0]['excerpt'])!=norm(text):raise ValueError('cell mismatch')
    return 'single_page'
def main():
    for p,v in PINS.items():
        if sha(p.read_bytes())!=v:raise ValueError(f'pin mismatch: {p.name}')
    m=json.loads(MANIFEST.read_text()); comp=json.loads(COMPARISON.read_text()); part=next(p for p in m['parts'] if p['path'].endswith('items-00031.jsonl.gz'))
    raw=(ROOT/part['path']).read_bytes()
    if len(raw)!=part['bytes'] or sha(raw)!=part['sha256']:raise ValueError('compressed shard mismatch')
    decoded=gzip.decompress(raw);lines=decoded.splitlines(keepends=True)
    if len(decoded)!=part['decoded_bytes'] or sha(decoded)!=part['decoded_sha256'] or len(lines)!=part['records']:raise ValueError('decoded shard mismatch')
    items=[v for l in lines if (v:=json.loads(l)).get('source_id')==SOURCE and v.get('code')]
    index={i['id']:i for i in comp['items'] if i.get('code')}
    if len(items)!=87 or len(index)!=87 or {i['id'] for i in items}!=set(index) or len({i['code'] for i in items})!=87:raise ValueError('scope mismatch')
    doc=fitz.open(PDF);rows=[]
    for item in sorted(items,key=lambda a:a['code']):
        r=index[item['id']]
        if r['code']!=item['code'] or r['text_sha256']!=sha(item['text'].encode()) or r['evidence']!=item['evidence']:raise ValueError('comparison binding mismatch')
        clips=[doc[e['page']-1].get_text('text',clip=fitz.Rect(e['bbox'])) for e in item['evidence']]
        mode=check(item,clips)
        rows.append({'id':item['id'],'code':item['code'],'text_sha256':r['text_sha256'],'mode':mode,'pages':[e['page'] for e in item['evidence']]})
    print(json.dumps({'schema':'mt-existing-cells-v1','manifest_sha256':PINS[MANIFEST],'pdf_sha256':PINS[PDF],'comparison_sha256':PINS[COMPARISON],'shard_sha256':part['sha256'],'script_sha256':sha(Path(__file__).read_bytes()),'items':len(rows),'single_page':sum(r['mode']=='single_page' for r in rows),'cross_page':sum(r['mode']=='cross_page' for r in rows),'rows':rows,'limitations':['Extração textual nativa limitada aos bboxes existentes não demonstra conteúdo omitido fora deles','Não valida posição local, hierarquia, relações, itens ausentes, censo independente, vigência ou aceite','Três continuações são vinculadas às páginas e colunas existentes; o alinhamento visual completo não é demonstrado']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
