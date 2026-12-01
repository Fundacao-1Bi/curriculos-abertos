import hashlib,json
from pathlib import Path
import fitz
R=Path(__file__).resolve().parents[3]; H=Path(__file__).parent;sha=lambda b:hashlib.sha256(b).hexdigest()
pdf=R/'data/raw/SP/sp-curriculo-eief-isbn.pdf';assert sha(pdf.read_bytes())=='f66612bba5f7a5e282a05bdcdfaad9761f34a2097b701f02b55321f1d9ffb500'
draft=(H/'position-delta-draft-v4.json').read_bytes();assert sha(draft)=='841eee86cb3d47ae2bad5b584421b7776790bcc9afb0824830eee7bf62b4b642'
doc=fitz.open(pdf);pages=[]
for n in range(45,54):
 p=doc[n-1];pix=p.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csRGB,alpha=False,annots=False);name=f'primary-page-{n}-144dpi.png'; path=H/name
 with path.open('xb') as f:f.write(pix.tobytes('png'))
 pages.append({'page':n,'path':str(path.relative_to(R)),'png_sha256':sha(path.read_bytes()),'samples_sha256':sha(pix.samples),'width':pix.width,'height':pix.height,'pdf_rect':list(p.rect)})
out={'schema':'sp-ei-independent-review-material/1','source_sha256':sha(pdf.read_bytes()),'position_draft_sha256':sha(draft),'render_method':'pymupdf-rgb-144dpi-v1','pages':pages,'limits':['Review material only: rendering and hashes are not human or automated visual review, nor proof of position scope.','Field and age columns can continue on following pages; reviewer must inspect boundaries and binding.']}
with (H/'visual-review-material.json').open('x') as f:json.dump(out,f,ensure_ascii=False,indent=2);f.write('\n')
print('rendered',len(pages))
