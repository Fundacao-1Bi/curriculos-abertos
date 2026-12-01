#!/usr/bin/env python3
"""Materialize reviewed ES EM adapters with their pinned historical runtime.

No extraction, database, receipt installation, publication or pointer mutation.
The six historical cache/adapter replays are inputs, not current-runtime claims.
Run only after the common-base integrator admits this serial operation.
"""
from __future__ import annotations
import argparse
from collections import Counter
import copy
from decimal import Decimal
import gzip
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'var/jobs/ro-rcro-ef-ocr-candidate-20261104/candidate-root'
INGEST_SHA = '699a8b85191162c7784538923e63628c7a589870797bd873f19c75b3383cfe8d'
BASE = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'
CATALOG = 'data/manifests/bncc-southeast.json'
CATALOG_SHA = 'ad2e84b524b0cf8f5376db5232bb7afd97a6e76ad51b7727404732a95301353a'
CATALOG_PREIMAGE = 'var/jobs/common-base-consolidation-20261105T1911Z/bncc-southeast-before-applicability.json'
REPLAY = 'docs/evidence/es-em-core-current-replay-20261103.json'
REPLAY_SHA = 'e1a947d2a9e1c75c611b9da76a7fe8b91a28fd0651f11331a88a2651af21aad4'
VERIFICATION = 'docs/evidence/source-audit-southeast-uncoded/em-core/verification.json'
VERIFICATION_SHA = 'b10f2b10662e5829ccdb0b0fb69f387bcb461adde43290f09ad48277fb4238de'
LINEAGE = 'var/jobs/common-base-consolidation-20261105T1911Z/ca41-eca-lineage.json'
LINEAGE_SHA = 'f9f61a5c39eb54a7dd975c45651786e3bba72f0da1878cd612e507f59890ceb2'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()


def pin(path, digest):
    path = Path(path).resolve()
    if not path.is_relative_to(ROOT) or sha(path) != digest:
        raise ValueError('Pinned input differs: ' + str(path))
    return path


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def equal(left, right):
    from json_exact_values import json_values_equal
    return json_values_equal(json.loads(stable(left), parse_float=Decimal), json.loads(stable(right), parse_float=Decimal))


def dump(path, value):
    with Path(path).open('x') as f:
        json.dump(value, f, ensure_ascii=False, sort_keys=True, indent=2); f.write('\n')


def references(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ('ocr_reference_path', 'position_review_path') and isinstance(child, str): yield child
            yield from references(child)
    elif isinstance(value, list):
        for child in value: yield from references(child)


def link(name, work, resources):
    source = (ROOT / name).resolve()
    if not source.is_relative_to(ROOT) or not source.is_file(): raise ValueError('Input absent or outside root: ' + name)
    target = work / name; target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists(): return
    os.link(source, target)
    resources.append({'path': str(target.relative_to(ROOT)), 'source': name, 'sha256': sha(source),
                      'bytes': source.stat().st_size, 'mode': 'read-only-input-hardlink'})


def extract_baselines(base, source_ids, directory):
    handles = {sid: (directory / (sid + '.jsonl')).open('xb') for sid in source_ids}
    result = {sid: [] for sid in source_ids}
    raw = {sid: {} for sid in source_ids}
    try:
        for part in base['parts']:
            if part['kind'] != 'items': continue
            path = pin(ROOT / part['path'], part['sha256'])
            if path.stat().st_size != part['bytes']: raise ValueError('Compressed size mismatch')
            h = hashlib.sha256(); count = size = 0
            with gzip.open(path, 'rb') as stream:
                for line in stream:
                    h.update(line); count += 1; size += len(line)
                    row = json.loads(line); sid = row.get('source_id')
                    if sid in source_ids:
                        if row['id'] in raw[sid]: raise ValueError('Duplicate baseline ID')
                        handles[sid].write(line); result[sid].append(row); raw[sid][row['id']] = line
            if (h.hexdigest(), count, size) != (part['decoded_sha256'], part['records'], part['decoded_bytes']):
                raise ValueError('Decoded checksum mismatch')
    finally:
        for f in handles.values(): f.close()
    return result, raw


def reuse_baselines(source_ids, supplied, directory):
    """Reuse the integrator's exact ECA source preimages without a national scan."""
    supplied = supplied.resolve()
    if not supplied.is_relative_to(ROOT): raise ValueError('Baseline input escapes workspace')
    lineage = json.loads(pin(ROOT / LINEAGE, LINEAGE_SHA).read_bytes())
    if lineage['successor']['sha256'] != BASE_SHA: raise ValueError('Baseline index pins another publication')
    result, raw = {}, {}
    for sid in source_ids:
        expected = lineage['source_preimages'][sid]
        source = pin(supplied / (sid + '.jsonl'), expected['jsonl_sha256'])
        rows, lines = [], {}
        with source.open('rb') as f:
            for line in f:
                row = json.loads(line)
                if row.get('source_id') != sid or row['id'] in lines: raise ValueError('Invalid baseline source/ID')
                rows.append(row); lines[row['id']] = line
        if len(rows) != expected['count']: raise ValueError('Baseline count differs from exact ECA index')
        os.link(source, directory / (sid + '.jsonl'))
        result[sid], raw[sid] = rows, lines
    return result, raw


def check_refs(items):
    by_id = {r['id']: r for r in items}
    if len(by_id) != len(items): raise ValueError('Duplicate IDs')
    for item in items:
        seen = {item['id']}; parent = item.get('parent_id')
        while parent:
            if parent not in by_id or parent in seen: raise ValueError('Dangling or cyclic parent')
            seen.add(parent); parent = by_id[parent].get('parent_id')
        for field in ('structural_context_ids', 'structural_competency_ids'):
            if any(key not in by_id for key in item.get(field, [])): raise ValueError('Dangling ' + field)


def retain_events(old, new):
    if old is None: return new
    result = copy.deepcopy(new); events = copy.deepcopy(old.get('review_events', []))
    for event in new.get('review_events', []):
        if not any(equal(event, prior) for prior in events): events.append(copy.deepcopy(event))
    if not equal(old, new):
        events.append({'actor_type': 'automated', 'actor_id': 'codex:common-base-es-historical-port',
                       'method': 'pinned-20261103-six-core-adapters/1', 'at': '2026-11-05T19:11:00+00:00',
                       'result': 'historical_reviewed_adapter_hierarchy_port_no_current_runtime_claim',
                       'replay_path': REPLAY, 'replay_sha256': REPLAY_SHA})
    result['review_events'] = events
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--output-dir', required=True)
    p.add_argument('--baseline-dir', help='Previously staged ECA source JSONL; exact hashes/counts checked against pinned lineage index')
    args = p.parse_args(); out = (ROOT / args.output_dir).resolve()
    if not out.is_relative_to(ROOT) or out.exists(): raise ValueError('Fresh workspace output directory required')
    base = json.loads(pin(ROOT / BASE, BASE_SHA).read_bytes())
    replay = json.loads(pin(ROOT / REPLAY, REPLAY_SHA).read_bytes())
    verify = json.loads(pin(ROOT / VERIFICATION, VERIFICATION_SHA).read_bytes())
    # APP 05/11 updates SP in this shared catalogue. Consume the exact original
    # catalogue preimage and independently require all six ES Source objects to
    # remain identical, rather than borrowing unrelated newer source metadata.
    current_catalog_sha = sha(ROOT / CATALOG)
    catalog_input = CATALOG if current_catalog_sha == CATALOG_SHA else CATALOG_PREIMAGE
    catalog = {s['id']: s for s in json.loads(pin(ROOT / catalog_input, CATALOG_SHA).read_bytes())}
    current_catalog = {s['id']: s for s in json.loads((ROOT / CATALOG).read_bytes())}
    catalog_changes = sorted(sid for sid in set(catalog) | set(current_catalog)
                             if stable(catalog.get(sid)) != stable(current_catalog.get(sid)))
    pin(ARCHIVE / 'pipeline/ingest.py', INGEST_SHA)
    if replay['status'] != 'passed_current_cache_sidecar_schema_hierarchy_replay' or not verify['passed']:
        raise ValueError('Historical review did not pass')
    specs = {s['source_id']: s for s in replay['sources']}
    if len(specs) != 6 or sum(s['final_item_count'] for s in specs.values()) != 4747:
        raise ValueError('Six-source historical replay partition changed')
    sources = {sid: copy.deepcopy(catalog[sid]) for sid in specs}
    if any(stable(current_catalog.get(sid)) != stable(catalog[sid]) for sid in specs):
        raise ValueError('ES source metadata changed after the reviewed catalogue snapshot')
    if any(not sid.startswith('sp-') for sid in catalog_changes):
        raise ValueError('Unexpected non-SP change in the shared catalogue')
    caches = {}
    for sid, spec in specs.items():
        source = sources[sid]
        if source['sha256'] != spec['source_sha256'] or source['uncoded_items_path'] != spec['sidecar_path']:
            raise ValueError('Source identity mismatch')
        cache_path = pin(ROOT / spec['cache_path'], spec['cache_sha256'])
        pin(ROOT / spec['sidecar_path'], spec['sidecar_sha256']); pin(ROOT / source['local_path'], source['sha256'])
        caches[sid] = json.loads(cache_path.read_bytes())
    out.mkdir(parents=True); work = out / 'historical-runtime'; (work / 'pipeline').mkdir(parents=True)
    resources = []
    for source in sorted((ARCHIVE / 'pipeline').glob('*.py')):
        target = work / 'pipeline' / source.name; shutil.copyfile(source, target)
        resources.append({'path': str(target.relative_to(ROOT)), 'source': str(source.relative_to(ROOT)),
                          'sha256': sha(source), 'bytes': source.stat().st_size, 'mode': 'exact-parser-copy'})
    (work / 'data/manifests').mkdir(parents=True)
    dump(work / CATALOG, list(sources.values()))
    for sid, source in sources.items():
        for name in [source['local_path'], source['uncoded_items_path'], specs[sid]['cache_path']]: link(name, work, resources)
        for name in set(references(source)) | set(references(caches[sid])) | set(references(json.loads((ROOT / source['uncoded_items_path']).read_bytes()))):
            link(name, work, resources)
    for name in ['data/schema/1.1.0.json']: link(name, work, resources)
    sys.path.insert(0, str(work / 'pipeline')); sys.path.append(str(ROOT / 'pipeline'))
    ingest = importlib.import_module('ingest'); validation = importlib.import_module('validate_artifact')
    schema = validation.validators(work)['Learning']; runtime = ingest.runtime_identity()
    baseline_dir = out / 'source-baselines'; baseline_dir.mkdir()
    baselines, raw = (reuse_baselines(set(sources), ROOT / args.baseline_dir, baseline_dir)
                      if args.baseline_dir else extract_baselines(base, set(sources), baseline_dir))
    staged = {}; reports = []
    for sid, spec in specs.items():
        source = sources[sid]; source['manifest_path'] = CATALOG; cache = copy.deepcopy(caches[sid])
        if (cache['parser_fingerprint'] != ingest.parser_fingerprint(source)
                or cache['extraction_config_sha256'] != ingest.extraction_config_hash(source)
                or cache['runtime'] != runtime
                or len(cache['pages']) != cache['document_page_count']):
            raise ValueError('Historical parser/runtime/cache identity mismatch: ' + sid)
        errors = []; adapted = ingest.source_uncoded_items([source], {sid: cache}, errors)
        if errors or len(adapted) != spec['sidecar_item_count']: raise ValueError('Sidecar literal verification failed: ' + sid)
        generated = ingest.attach_hierarchy(ingest.finalize_items(cache['items'] + adapted, [source]), [source])
        if len(generated) != spec['final_item_count']: raise ValueError('Historical final count differs: ' + sid)
        before = {r['id']: r for r in baselines[sid]}; by_id = {r['id']: r for r in generated}
        omitted = sorted(set(before) - set(by_id)); added = sorted(set(by_id) - set(before))
        removed_coded = [key for key in omitted if before[key].get('code')]
        if any(before[key]['evidence'][0]['page'] not in source.get('non_curricular_code_pages', []) for key in removed_coded):
            raise ValueError('Unreviewed coded item removal: ' + sid + ': ' + str(removed_coded[:5]))
        # Existing code/text/position/evidence must survive the reviewed hierarchy
        # additions. A new parser cannot silently revise the coded corpus here.
        core_changed = []
        for key in set(before) & set(by_id):
            if before[key].get('code'):
                fields = ['id', 'source_id', 'uf', 'code', 'text', 'positions', 'evidence']
                if any(not equal(before[key].get(k), by_id[key].get(k)) for k in fields): core_changed.append(key)
        if core_changed: raise ValueError('Coded documentary fields changed without a delta review: ' + sid + ': ' + str(core_changed[:5]))
        selected = []
        hierarchy_fields = ('parent_id', 'structural_context_ids', 'structural_competency_ids',
                            'hierarchy_evidence', 'hierarchy_origin')
        unexpected_cache_additions = [item['id'] for item in generated
                                     if item['id'] not in before and not item.get('document_specific_adapter')]
        if unexpected_cache_additions:
            raise ValueError('Unreviewed new cache records: ' + sid + ': ' + str(unexpected_cache_additions[:5]))
        for item in generated:
            old = before.get(item['id'])
            if old is not None and not item.get('document_specific_adapter'):
                # The review approved hierarchy attachment, not a fresh textual,
                # OCR, flag or provenance rewrite of the cached coded corpus.
                revised = copy.deepcopy(old)
                for field in hierarchy_fields:
                    if field in item: revised[field] = copy.deepcopy(item[field])
                selected.append(copy.deepcopy(old) if equal(old, revised) else retain_events(old, revised))
            else:
                selected.append(copy.deepcopy(old) if old is not None and equal(old, item) else retain_events(old, item))
        # Word ownership by the adapter census is not proof that every word in
        # a generic ECA page-context payload survived its externally retained
        # coded records. Keep every such page context exactly, instead of
        # claiming full-text equivalence or silently discarding its context.
        retained_contexts = []
        for key in omitted:
            old = before[key]
            if old.get('kind') != 'secao_normativa' or old.get('code'):
                raise ValueError('Only documentary page contexts may be omitted by the reviewed adapter: ' + sid + ': ' + key)
            selected.append(copy.deepcopy(old)); retained_contexts.append(key)
        check_refs(selected)
        for item in selected: schema.validate(item)
        final = {r['id']: r for r in selected}
        removed = sorted(set(before) - set(final)); added = sorted(set(final) - set(before))
        changed = sorted(key for key in set(before) & set(final) if not equal(before[key], final[key]))
        if removed: raise ValueError('Conservative ES port must not remove any ECA record')
        directory = out / sid; directory.mkdir()
        target = directory / 'items.jsonl'; untouched = hashlib.sha256(); untouched_count = 0
        with target.open('xb') as f:
            for item in selected:
                if item['id'] in before and equal(before[item['id']], item):
                    line = raw[sid][item['id']]; untouched.update(line); untouched_count += 1
                else: line = stable(item) + b'\n'
                f.write(line)
        # Preserve actual historical extraction provenance; no current-parser flag.
        source['extraction'] = {'revision': ingest.EXTRACTION_REVISION, 'page_count': cache['document_page_count'],
            'parser_fingerprint': cache['parser_fingerprint'], 'extraction_config_sha256': cache['extraction_config_sha256'],
            'runtime': cache['runtime'], 'ocr_pending': cache.get('ocr_pending', False),
            'quality': cache.get('quality', {}), 'reconciliation_status': 'pending_documentary_reconciliation'}
        dump(directory / 'source.json', source)
        samples = ingest.stratified_samples(selected, {sid: cache}, [source]); dump(directory / 'samples.json', samples)
        changes = [{'item_id': key, 'operation': 'remove', 'page': before[key]['evidence'][0]['page'],
                    'coded': bool(before[key].get('code'))} for key in removed]
        changes += [{'item_id': key, 'operation': 'add', 'page': final[key]['evidence'][0]['page']} for key in added]
        changes += [{'item_id': key, 'operation': 'replace', 'page': final[key]['evidence'][0]['page'],
                     'fields': sorted(k for k in set(before[key]) | set(final[key]) if not equal(before[key].get(k), final[key].get(k)))} for key in changed]
        report = {'source_id': sid, 'baseline_count': len(before), 'staged_count': len(selected), 'added': len(added),
            'removed': len(removed), 'changed': len(changed), 'changes': changes,
            'existing_coded_core_fields_preserved': True, 'coded_removed_only_on_reviewed_noncurricular_pages': removed_coded,
            'new_records_are_literal_verified_adapter_records_only': True,
            'cache_records_preserved_except_declared_reviewed_hierarchy': True,
            'retained_documentary_context_count': len(retained_contexts),
            'retained_documentary_context_ids': retained_contexts,
            'retained_documentary_context_payloads_byte_preserved': True,
            'context_preservation_reason': 'No complete per-preimage proof binds all ECA page-context text to the union of new nodes and retained external coded records. Preserve original secao_normativa records as documentary context; not new learning, not a census or completeness claim.',
            'untouched_count': untouched_count, 'untouched_jsonl_sha256': untouched.hexdigest(),
            'items_path': str(target.relative_to(ROOT)), 'items_sha256': sha(target),
            'source_path': str((directory / 'source.json').relative_to(ROOT)), 'source_sha256': sha(directory / 'source.json'),
            'samples_path': str((directory / 'samples.json').relative_to(ROOT)), 'samples_sha256': sha(directory / 'samples.json'),
            'sample_count': len(samples), 'sample_literal_failures': sum(not s.get('literal_text_in_page') for s in samples),
            'source_cache_ocr_processing_pending': bool(cache.get('ocr_pending')),
            'baseline_path': str((baseline_dir / (sid + '.jsonl')).relative_to(ROOT)), 'baseline_sha256': sha(baseline_dir / (sid + '.jsonl')),
            'historical_replay': spec, 'current_runtime_acceptance': False, 'SourceWhole_or_UF_ready_claimed': False}
        dump(directory / 'report.json', report); reports.append(report); staged[sid] = selected
        print(sid, len(before), '->', len(selected), flush=True)
    # Conservative per-row metric refresh; any affected row remains pending.
    coverage = []
    all_before = [item for group in baselines.values() for item in group]
    all_after = [item for group in staged.values() for item in group]
    for original in base['coverage']:
        if not set(original.get('source_ids', [])) & set(sources): continue
        row = copy.deepcopy(original); stage, component = row.get('stage'), row.get('component')
        def relevant(item):
            return item['source_id'] in row['source_ids'] and any(p.get('stage') == stage and (component is None or p.get('component') == component or p.get('area') == component) for p in item.get('positions', []))
        old = [i for i in all_before if relevant(i)]; new = [i for i in all_after if relevant(i)]
        row['item_count'] = row.get('item_count', 0) - len(old) + len(new)
        kinds = Counter(row.get('learning_types', {})); kinds.subtract(Counter(i['kind'] for i in old)); kinds.update(Counter(i['kind'] for i in new))
        if any(v < 0 for v in kinds.values()): raise ValueError('Coverage metric preimage mismatch')
        row['learning_types'] = {k: v for k, v in kinds.items() if v}
        row['items_with_evidence'] = row.get('items_with_evidence', 0) - sum(bool(i.get('evidence')) for i in old) + sum(bool(i.get('evidence')) for i in new)
        row.update(ready=False, reconciled=False, whole_source_reconciliation_complete=False,
                   editorial_completeness='pending_revalidation', national_release_ready=False)
        reason = 'Atualização de fonte exige nova reconciliação documental deste recorte.'
        row['pending'] = list(dict.fromkeys(row.get('pending', []) + [reason])); coverage.append(row)
    dump(out / 'coverage.json', coverage); dump(out / 'resources.json', resources)
    summary = {'schema': 'common-base-es-historical-stage/1', 'stage_revision': 3, 'sources': reports,
        'base': {'path': BASE, 'sha256': BASE_SHA}, 'catalog': {'path': catalog_input, 'sha256': CATALOG_SHA},
        'source_baseline_reuse': {'input_directory': args.baseline_dir,
                                 'exact_eca_index_path': LINEAGE,
                                 'exact_eca_index_sha256': LINEAGE_SHA} if args.baseline_dir else None,
        'current_catalog': {'path': CATALOG, 'sha256': current_catalog_sha,
                            'changed_source_ids': catalog_changes, 'six_es_source_objects_unchanged': True},
        'historical_replay': {'path': REPLAY, 'sha256': REPLAY_SHA},
        'independent_verification': {'path': VERIFICATION, 'sha256': VERIFICATION_SHA},
        'historical_parser': ingest.parser_fingerprint(), 'historical_runtime': runtime,
        'coverage_path': str((out / 'coverage.json').relative_to(ROOT)), 'coverage_sha256': sha(out / 'coverage.json'),
        'preserved_documentary_context_records': sum(r['retained_documentary_context_count'] for r in reports),
        'context_policy': 'All 404 original ECA page contexts remain byte-exact secao_normativa records. Their contextual role must not satisfy structured-learning acceptance. Semantic overlap with new structured nodes remains explicit; no new learning or census count is inferred.',
        'limitations': ['Sidecar literal/schema/hierarchy proof; no SourceWhole, UF readiness, applicability or progressive census acceptance.',
                        'Relations remain base records and require a dangling-member check by the compositor.',
                        'Existing coded fields are preserved; only explicitly reviewed noncurricular pages may remove code mentions.',
                        'Every preexisting resource remains retained; only historical-runtime files materialized.',
                        'A source cache may retain OCR processing pending; that does not certify the unprocessed regions or SourceWhole.']}
    dump(out / 'report.json', summary)
    print(json.dumps({'report': str((out / 'report.json').relative_to(ROOT)), 'sources': len(reports), 'items': sum(r['staged_count'] for r in reports)}))


if __name__ == '__main__': main()
