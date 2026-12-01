"""Tiny fully synthetic input exercising real ingest under the receipt bridge."""
import hashlib
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

root=Path(sys.argv[2]).resolve()
sys.path.insert(0,str(root/'pipeline'))
import ingest
import distribution
import qa_source_receipt_worker as bridge

if sys.argv[1]=='setup':
    import pymupdf
    from receipt_input_snapshot import capture
    for path in ('data/bundles','data/manifests','data/extracted','data/schema','var/jobs'):
        (root/path).mkdir(parents=True,exist_ok=True)
    doc=pymupdf.open();page=doc.new_page();page.insert_text((72,72),'EF01CI01 Texto sintetico de ciencias para fixture.')
    doc.save(root/'source.pdf');doc.close()
    digest=ingest.sha_file(root/'source.pdf')
    source={'id':'s','uf':'SP','title':'Synthetic fixture','issuer':'Fixture',
       'official_url':'https://example.gov.br','artifact_url':None,'local_path':'source.pdf',
       'sha256':digest,'stages':['EF'],'components':['Ciências'],'document_type':'referencial_curricular',
       'normative_parts':['Core'],'redistribution':'fixture','status':'extracted','collected_at':'2025-01-01T00:00:00Z'}
    (root/'data/manifests/sources.json').write_text(json.dumps({'sources':[source]}))
    source=ingest.load_sources()[0]
    item=ingest.make_item(source,'EF01CI01','Texto sintetico de ciencias para fixture.',1,'fixture','fixture')
    cache={'source_id':'s','sha256':digest,'extraction_revision':ingest.EXTRACTION_REVISION,
       'extraction_config_sha256':ingest.extraction_config_hash(source),'parser_fingerprint':ingest.source_parser_fingerprint(source,ingest.LOADED_PARSER_FINGERPRINT),
       'runtime':ingest.runtime_identity(),'page_count':1,'code_mentions':1,'coded_items':1,
       'reconciliation_status':'pending','ocr_pending':False,'quality':{},'pages':[{'page':1,'text':'EF01CI01 Texto sintetico de ciencias para fixture.'}],'items':[item]}
    cache_path=root/'data/extracted'/f'{digest}-{ingest.EXTRACTION_REVISION}.json';ingest.write_extraction_cache(cache_path,cache)
    br={**source,'id':'br','uf':'BR','title':'Synthetic national fixture'}
    national=ingest.make_item(br,'EF01CI01','Texto nacional sintetico.',1,'fixture','national')
    national=ingest.finalize_items([national],[br])[0]
    schema=root/'data/schema/1.1.0.json'
    metadata={'schema_version':'1.1.0','schema_path':'data/schema/1.1.0.json','schema_sha256':ingest.sha_file(schema),
       'created_at':'2025-01-01T00:00:00Z','national_release_ready':False,'sources':[br],
       'publication_kind':'incomplete_documentary_candidate'}
    base,path,_,_=distribution.write_publication(root,metadata,[national],[],advertise=False)
    rel=str(path.relative_to(root));cache_rel=str(cache_path.relative_to(root))
    snapshot=capture(root,'s',rel,'data/schema/1.1.0.json',ingest.runtime_identity(),cache_rel)
    (root/'receipt-input-snapshot.json').write_text(json.dumps(snapshot))
    print(json.dumps({'base':rel,'base_publication':base['id'],'cache':cache_rel}))
elif sys.argv[1]=='run':
    run=os.environ['QA_EXECUTOR_RUN_ID']
    args=SimpleNamespace(job_id=run,cached_only=True,force=False,base_artifact=sys.argv[3],base_publication=sys.argv[4],source='s',uf=None,target_source_id=None,reconciliation_root=None)
    bridge.run_guarded_ingest(ingest,args)
else:raise SystemExit('unknown mode')
