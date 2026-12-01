"""Render small proposal sheets for visual review; refuses to overwrite."""
import argparse, hashlib, io, json
from pathlib import Path
import fitz
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[4]
HERE = Path(__file__).resolve().parent
PDF = ROOT / 'data/raw/SC/sc-cb-eief-2019-atual.pdf'
PROPOSAL = HERE / 'typography-proposal.json'
sha = lambda data: hashlib.sha256(data).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-dir', type=Path, required=True,
        help='Diretório já registrado para retenção, sem as folhas de saída')
    out = parser.parse_args().output_dir.resolve()
    pdf = PDF.read_bytes()
    assert sha(pdf) == '21c4835c6bf6bc752de83cfea4e7190c56be591811ff9bdcab931ee3c6ee291c'
    content = PROPOSAL.read_bytes()
    assert sha(content) == 'c8151b405ef56371b7d068864050ed65f4ffd24296eafa225930d47625a95f32'
    rows = json.loads(content)['proposals']; assert len(rows) == 39
    assert out.is_dir()
    # These files are already retained. A future run must choose and register
    # a new directory rather than overwriting or deleting the existing proof.
    outputs = [out / f'typography-sheet-{i+1:02}.png' for i in range(4)]
    assert not any(p.exists() for p in outputs)
    doc = fitz.open(stream=pdf, filetype='pdf')
    for index, path in enumerate(outputs):
        columns = [[], []]
        for i, row in enumerate(rows[index*10:(index+1)*10]):
            pix = doc[row['page']-1].get_pixmap(matrix=fitz.Matrix(2.5, 2.5),
                clip=fitz.Rect(row['bbox']), alpha=False)
            img = Image.open(io.BytesIO(pix.tobytes('png'))).convert('RGB')
            assert img.width <= 485
            columns[i % 2].append((index*10+i+1, row, img))
        height = max(sum(img.height+36 for _, _, img in col) for col in columns)+10
        sheet = Image.new('RGB', (1000, height), 'white'); draw = ImageDraw.Draw(sheet)
        for c, column in enumerate(columns):
            y = 5
            for number, row, img in column:
                label = f"{number}. p{row['page']} {row['code']} {row['id'].split(':')[-1][:6]}"
                draw.text((c*500+3, y), label, fill='black')
                sheet.paste(img, (c*500+3, y+21)); y += img.height+36
        with path.open('xb') as stream: sheet.save(stream, format='PNG')
        print(path, sha(path.read_bytes()))

if __name__ == '__main__': main()
