#!/usr/bin/env python3
"""Audit the historical PB cache against current source/runtime, without writes to data."""
import ast
import datetime
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'pipeline'))
import pymupdf
from ingest import (EXTRACTION_REVISION, LOADED_PARSER_FINGERPRINT, canonical,
                    extraction_config_hash, load_sources, read_extraction_cache,
                    runtime_identity, source_parser_fingerprint)

OUTPUT = Path(__file__).with_name('cache-compatibility.json')
OLD_COMMIT = '9ffddef0ac74'
OLD_SHA256 = '43596d25adc3db4ae40b54bf16ff1b78ff789cff0ab37f89d559866a8aa32368'
RECEIPT = ROOT / 'data/bundles/ca-ce95aa72db0a5084067e.manifest.json'
RECEIPT_SHA = '229be16dd485dcc7a673af08b0c16eac8a26578be9a8dbf55227fc79f75dc833'
FIELDS = ('id','uf','curriculum_id','stages','document_type','doc_type','components',
 'stage_component_inventory','normative_parts','non_curricular_code_pages','code_rules',
 'position_contexts','structure_sections','uncoded_items_path','layout_rules','extraction_pages',
 'scope_pages','page_text_end_markers','requires_ocr','native_text_order','native_text_order_pages',
 'glyph_replacements','page_regions','extraction_page_ranges','adapter_authority','cell_text_mode',
 'document_role_adapter','position_review_path','position_review_sha256')

def digest(data): return hashlib.sha256(data).hexdigest()
def functions(data):
    module = ast.parse(data)
    return {node.name: ast.dump(node, include_attributes=False) for node in module.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}

if OUTPUT.exists(): raise RuntimeError('Report exists; preserve immutable evidence')
old_code = subprocess.check_output(['git', 'show', OLD_COMMIT + ':pipeline/ingest.py'], cwd=ROOT)
if digest(old_code) != OLD_SHA256: raise ValueError('Git input is not the recorded historical parser')
receipt_bytes = RECEIPT.read_bytes()
if digest(receipt_bytes) != RECEIPT_SHA: raise ValueError('Receipt SHA differs')
source = next(s for s in load_sources() if s['id'] == 'pb-pcem')
old_source = next(s for s in json.loads(receipt_bytes)['sources'] if s['id'] == 'pb-pcem')
cache_path = ROOT / 'data/extracted' / f"{source['sha256']}-{EXTRACTION_REVISION}.json"
cache = read_extraction_cache(cache_path)
if cache is None: raise ValueError('Extraction cache sidecar mismatch')
sidecar_path = ROOT / source['uncoded_items_path']
sidecar = json.loads(sidecar_path.read_bytes())
old_config = {key: source.get(key) for key in FIELDS}
old_config.update(native_engine={'name': 'PyMuPDF', 'version': pymupdf.__version__},
                  extraction_revision=EXTRACTION_REVISION,
                  parser_fingerprint=cache['parser_fingerprint'], runtime=runtime_identity(),
                  uncoded_items_sha256=digest(sidecar_path.read_bytes()))
if source.get('position_review_path'):
    raise ValueError('PB source now uses a position review; this reconstruction needs updating')
current_fp = source_parser_fingerprint(source, LOADED_PARSER_FINGERPRINT)
cached_fp = cache['parser_fingerprint']
old_ast, current_ast = functions(old_code), functions((ROOT/'pipeline/ingest.py').read_bytes())
changed_functions = sorted(name for name in old_ast.keys() & current_ast.keys()
                           if old_ast[name] != current_ast[name])
report = {
 'generated_at': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'actor_type': 'automated',
 'historical_ingest_git_commit': OLD_COMMIT, 'historical_ingest_sha256': OLD_SHA256,
 'current_ingest_sha256': digest((ROOT/'pipeline/ingest.py').read_bytes()),
 'source': source['id'], 'source_sha256': source['sha256'], 'receipt_sha256': RECEIPT_SHA,
 'cache_path': str(cache_path.relative_to(ROOT)), 'cache_sha256': digest(cache_path.read_bytes()),
 'cache_sidecar_valid': True, 'sidecar_path': str(sidecar_path.relative_to(ROOT)),
 'sidecar_sha256': digest(sidecar_path.read_bytes()),
 'runtime_cached': cache['runtime'], 'runtime_current': runtime_identity(),
 'runtime_equal': cache['runtime'] == runtime_identity(),
 'source_config_fields_changed': [key for key in FIELDS if source.get(key) != old_source.get(key)],
 'source_stage_component_position_aliases': source.get('stage_component_position_aliases'),
 'sidecar_item_parent_links': len(sidecar.get('item_parent_links', [])),
 'parser_cached_sha256': cached_fp['sha256'], 'parser_current_sha256': current_fp['sha256'],
 'parser_files_changed': sorted(key for key in cached_fp['files'].keys() | current_fp['files'].keys()
                                if cached_fp['files'].get(key) != current_fp['files'].get(key)),
 'cached_config_sha256': cache['extraction_config_sha256'],
 'reconstructed_old_config_sha256': digest(canonical(old_config)),
 'current_config_sha256': extraction_config_hash(source),
 'functions_changed_ast': changed_functions,
 'functions_added': sorted(current_ast.keys() - old_ast.keys()),
 'functions_removed': sorted(old_ast.keys() - current_ast.keys()),
 'extract_pdf_ast_equal': old_ast['extract_pdf'] == current_ast['extract_pdf'],
 'limits': ['AST equivalence of extract_pdf does not prove equivalence of all its dependencies or full packaging results.',
            'Finalization, hierarchy and coverage logic changed; replay and negative controls are required to establish impact on PB.',
            'The current cached-only guard rejects this cache; this report does not change a fingerprint, certify reuse, or produce a receipt.']}
OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps({'report': str(OUTPUT.relative_to(ROOT)), 'sha256': digest(OUTPUT.read_bytes()),
                  'bytes': OUTPUT.stat().st_size, 'reconstructed_matches_cache': report['cached_config_sha256']==report['reconstructed_old_config_sha256'],
                  'changed_functions': changed_functions, 'extract_pdf_ast_equal': report['extract_pdf_ast_equal']}, ensure_ascii=False))
