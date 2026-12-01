"""Synthetic source and learning payloads for receipt protocol tests only."""
import hashlib
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[2]
SCHEMA=PROJECT/'data/schema/1.1.0.json'
SOURCE={'id':'s','uf':'SP','title':'Synthetic fixture','issuer':'Fixture',
        'official_url':'https://example.gov.br','artifact_url':None,
        'stages':['EF'],'components':['Ciências'],'document_type':'referencial_curricular',
        'normative_parts':['Core'],'redistribution':'fixture','status':'extracted',
        'sha256':'a'*64,'local_path':'fixture.pdf'}
ITEM={'id':'a','curriculum_id':'s','source_id':'s','uf':'SP',
      'code':'EF01CI01','text':'Texto sintético','normalized_text':'texto sintético',
      'editorial_note':None,'kind':'habilidade','parent_id':None,
      'positions':[{'stage':'EF','component':'Ciências'}],
      'evidence':[{'source_id':'s','page':1,'section':'Core','excerpt':'Texto sintético'}],
      'extraction_revision':'page-cell-v1.5.0'}
META={'publication_kind':'source_update_receipt','target_source_ids':['s'],
      'created_at':'fixed','sources':[SOURCE], 'schema_version':'1.1.0',
      'schema_path':'data/schema/1.1.0.json','schema_sha256':hashlib.sha256(SCHEMA.read_bytes()).hexdigest()}

from receipt_producer_fingerprint import guarded_producer_fingerprint
META['guarded_receipt_producer']=guarded_producer_fingerprint(SCHEMA)
