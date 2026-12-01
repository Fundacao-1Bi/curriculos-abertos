#!/usr/bin/env python3
"""Inventário diagnóstico de códigos MT EI na camada nativa, não transcrição/censo integral."""
import collections
import hashlib
import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[3]
PDF = ROOT / 'data/raw/MT/mt-drc-ei-primario-2018.pdf'
EXPECTED = '2e09792783f770cb97325ebf3acc92ad672988a168519de9d84bdd5ac20eb30c'
CODE = re.compile(r'\bEI0[123](?:EO|CG|TS|EF|ET)\d{2}\b')

def main():
    digest = hashlib.sha256(PDF.read_bytes()).hexdigest()
    if digest != EXPECTED:
        raise ValueError('PDF differs from reviewed input')
    doc = fitz.open(PDF)
    if len(doc) != 76:
        raise ValueError('PDF page count changed')
    rows = []
    for page_no, page in enumerate(doc, 1):
        for word in page.get_text('words'):
            for match in CODE.finditer(word[4]):
                rows.append({'code': match.group(), 'page': page_no,
                             'bbox': [round(float(x), 3) for x in word[:4]]})
    counts = collections.Counter(r['code'] for r in rows)
    result = {'schema': 'mt-ei-native-identifiers-diagnostic/1',
              'pdf': 'data/raw/MT/mt-drc-ei-primario-2018.pdf',
              'pdf_sha256': digest, 'pages': len(doc),
              'unit': 'ocorrência reconhecida de código EI01/EI02/EI03 e EO/CG/TS/EF/ET',
              'total': len(rows), 'unique': len(counts),
              'duplicates': {k: v for k, v in sorted(counts.items()) if v > 1},
              'page_counts': dict(sorted(collections.Counter(str(r['page']) for r in rows).items(), key=lambda x: int(x[0]))),
              'rows': rows,
              'limitations': ['Texto nativo sujeito a falhas de extração; não identifica objetivos sem código ou códigos malformados',
                              'Não verifica corpo completo, ordem de leitura, edição, vigência ou integridade do candidato',
                              'Contagem de códigos não constitui censo documental nem aceite progressivo']}
    print(json.dumps(result, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
