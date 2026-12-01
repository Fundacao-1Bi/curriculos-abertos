"""Bounded SC typography adjudication; never changes the publication."""
import hashlib, json, unicodedata
from pathlib import Path
import fitz

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PDF = ROOT / 'data/raw/SC/sc-cb-eief-2019-atual.pdf'
PROPOSALS = HERE / 'typography-proposal.json'
OUTPUT = HERE / 'ei01cg02-p142-glyph-review-20261105.json'
sha = lambda b: hashlib.sha256(b).hexdigest()

def main():
    pdf = PDF.read_bytes()
    assert sha(pdf) == '21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c'
    b = PROPOSALS.read_bytes()
    assert sha(b) == 'c8151b405ef56371b7d068864050ed65f4ffd24296eafa225930d47625a95f32'
    proposals = json.loads(b)
    pending = [x for x in proposals['pending'] if x['id'] == 'ca:sc-cb-eief-2019-atual:5645ca0eaa127efb11cd']
    previous = [x for x in proposals['proposals'] if x['id'] == 'ca:sc-cb-eief-2019-atual:d015661f6b058e64a8ab']
    assert len(pending) == len(previous) == 1
    x, a = pending[0], previous[0]
    assert x['page'] == 142 and a['page'] == 136 and x['code'] == a['code'] == 'EI01CG02'
    assert x['proposed_text'] == a['proposed_text']
    assert sha(x['proposed_text'].encode()) == x['proposed_text_sha256'] == a['proposed_text_sha256']
    doc = fitz.open(stream=pdf, filetype='pdf')
    page = doc[141]
    rect = fitz.Rect(x['bbox'])
    text = page.get_text('text', clip=rect)
    normalized = ' '.join(unicodedata.normalize('NFKC', text.replace('\u00ad\n', '')).split())
    assert normalized == '(EI01CG02) ' + x['proposed_text'] + 'i'
    chars = []
    for block in page.get_text('rawdict', clip=rect)['blocks']:
        for line in block.get('lines', []):
            for span in line['spans']:
                chars.extend(span['chars'])
    zero = [c for c in chars if c['c'] == 'i' and c['bbox'][0] == c['bbox'][2]]
    assert len(zero) == 2
    index = chars.index(zero[0]); assert chars[index-1]['c'] == 'f' and chars[index+1]['c'] == 'a'
    assert chars.index(zero[1]) == len(chars)-1 and chars[-2]['c'] == '.'
    assert ''.join(c['c'] for c in chars).replace('\u00ad', '').endswith('desafiantes.i')
    images = ROOT / 'var/jobs/sc-ei-p142-visual-20261105'
    expected = {'page136-crop.png':'bd148ce80c41119b3156edfa04dbced8f36038a60bf885aa0586020ebefa800c',
                'page142-crop.png':'db5abdae250e14140f58f1c6741b33a18035c0352949ac8ec9f0ccac700491b5'}
    for name, digest in expected.items(): assert sha((images / name).read_bytes()) == digest
    result = {'kind':'bounded-automated-visual-glyph-review-not-receipt',
        'source_id':'sc-cb-eief-2019-atual', 'publication':proposals['publication'],
        'manifest_sha256':proposals['manifest_sha256'], 'pdf_sha256':sha(pdf),
        'proposal_sha256':sha(b), 'item_id':x['id'], 'code':x['code'], 'pdf_page':142,
        'bbox':x['bbox'], 'previous_text_sha256':x['previous_text_sha256'],
        'proposed_text_sha256':x['proposed_text_sha256'], 'comparison_item_id':a['id'],
        'comparison_page':136, 'zero_width_i_bboxes':[c['bbox'] for c in zero],
        'native_clip_text':normalized, 'image_sha256':expected,
        'finding':'A sequência bruta contém dois caracteres i de largura zero: um entre f e a e outro depois do ponto. Os recortes visuais das duas apresentações mostram desafiantes seguido de ponto; não se prova que o i final seja o mesmo glifo reordenado.',
        'limitations':['Revisão automatizada por agente; requer revisão independente.',
          'Não prova os outros 39 recortes, inventário completo, posições ou divergências entre apêndices.',
          'Não modifica corpus, recibo, amostras ou publicação.']}
    with OUTPUT.open('x', encoding='utf8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2); f.write('\n')
    print(sha(OUTPUT.read_bytes()))

if __name__ == '__main__': main()
