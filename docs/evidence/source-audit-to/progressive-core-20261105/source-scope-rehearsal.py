#!/usr/bin/env python3
"""Read-only source-level rehearsal, not a successor or acceptance report."""
import copy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
import pymupdf
from ingest import evidence_check
from progressive_delivery import inspect_progressive, make_position_reviewer, make_typographic_reviewer
from validate_artifact import validators

PINS = {
 'manifest': ('data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json','b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'),
 'delta': ('var/jobs/to-ei-stage-extract-20261105/to-ei-source-delta.json','97db4be22c1a8d61c966df11a2dea4b0a19e3a3a9a22bf0dee7b804776e3b512'),
 'samples': ('var/jobs/to-ei-position-binding-20261105/unbound-sample-drafts-with-position.json','e640390190b627ba9bd48396680774062d6739db7f8b669d4f415f0901cdae18'),
 'census': ('docs/evidence/source-audit-to/progressive-core-20261105/census-proposal-v2.json','20e711484d945259d50e99ebad60b8564b4550d2da2da92675ac283be2407aa4'),
}
def read(pin):
    path, expected = PINS[pin]
    raw=(ROOT/path).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=expected: raise ValueError(f'{pin} hash mismatch')
    return json.loads(raw)

def main():
    manifest,delta,drafts,census=(read(k) for k in ('manifest','delta','samples','census'))
    digest=PINS['manifest'][1]
    if any(value != digest for value in (delta['base_manifest_sha256'],drafts['base_manifest_sha256'],census['manifest_sha256'])):
        raise ValueError('different base manifests')
    if drafts['source_delta_sha256']!=PINS['delta'][1]: raise ValueError('different source delta')
    source=copy.deepcopy(next(s for s in manifest['sources'] if s['id']=='to-dct-ei'))
    if source['sha256']!=delta['source_pdf_sha256'] or source['sha256']!=census['source_pdf_sha256']:
        raise ValueError('different source PDFs')
    pdf=(ROOT/source['local_path']).resolve()
    if not pdf.is_relative_to(ROOT) or hashlib.sha256(pdf.read_bytes()).hexdigest()!=source['sha256']:
        raise ValueError('PDF binding failed')
    source['progressive_census']=census['census_proposal']
    items=delta['items']; samples=drafts['samples']
    schema=validators(ROOT,manifest['schema_version'])
    schema['Source'].validate(source)
    for item in items: schema['Learning'].validate(item)
    if len(items)!=459 or len({i['id'] for i in items})!=459 or len(samples)!=15: raise ValueError('counts or identities mismatch')
    if any(i['source_id']!=source['id'] or i['uf']!='TO' for i in items): raise ValueError('foreign item')
    doc=pymupdf.open(pdf)
    def literal(item, src):
        pages=[{'page':e['page'],'text':doc[e['page']-1].get_text('text',sort=not bool(src.get('glyph_replacements')))} for e in item['evidence']]
        return evidence_check(item, {'source_id':src['id'],'sha256':src['sha256'],'pages':pages,'source_text_decoding':src.get('glyph_replacements',[]),'source_native_text_order':src.get('native_text_order'),'source_native_text_order_pages':src.get('native_text_order_pages')},doc)
    def census_evidence(src,unit):
        return ' '.join(unit['excerpt'].split()) in ' '.join(doc[unit['evidence_page']-1].get_text('text',sort=not bool(src.get('glyph_replacements'))).split())
    bundle={'sources':[source], 'items':items, 'coverage':[], 'verification':{'samples':samples}}
    def run(b):
        return inspect_progressive(b,[source],('TO',),literal,census_evidence,typographic_sample_reviewer=make_typographic_reviewer(ROOT),position_reviewer=make_position_reviewer(ROOT))
    report=run(bundle)
    controls={}
    altered=copy.deepcopy(bundle); altered['verification']['samples'][0]['code']='INVALID'; controls['sample_code'] = bool(run(altered)['errors'])
    altered=copy.deepcopy(bundle); altered['items']=[i for i in altered['items'] if i['id']!=samples[0]['item_id']]; controls['missing_sample_item'] = bool(run(altered)['errors'])
    if not all(controls.values()): raise ValueError('negative control failed')
    doc.close()
    summary={'kind':'source-only-virtual-scope-rehearsal','pins':{k:v[1] for k,v in PINS.items()},'source_pdf_sha256':source['sha256'],'items':len(items),'samples':len(samples),'sample_revalidations':len(report['sample_revalidations']),'scope_readiness':report['scope_readiness'],'errors':report['errors'],'negative_controls':controls,'limits':['In-memory source-only rehearsal against staged source records, not a materialized successor or receipt.','Uses proposed census and samples; this does not establish absence of other sources or the full TO state.','No national artifact integrity, relations, cross-source preservation, SourceWhole, product operation or applicability validated.']}
    out=ROOT/'var/jobs/to-ei-source-scope-rehearsal-20261105.json'
    with out.open('x') as f: json.dump(summary,f,ensure_ascii=False,indent=2); f.write('\n')
    print(json.dumps({'output':str(out.relative_to(ROOT)), 'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'scope_readiness':report['scope_readiness'],'errors':report['errors'],'sample_revalidations':len(report['sample_revalidations'])},ensure_ascii=False))
if __name__=='__main__':main()
