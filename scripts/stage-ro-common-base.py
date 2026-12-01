#!/usr/bin/env python3
"""Stage reviewed RO deltas from pinned 04/11 inputs, without extraction or DB.

This is a historical-output materializer, not a current-runtime receipt builder.
The archived parser, exact source objects, caches and adapters are verified before
the official finalizer is invoked in an isolated input tree. Untargeted baseline
JSONL lines survive byte for byte. No cache, receipt, publication or pointer changes.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import sys
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'var/jobs/ro-rcro-ef-ocr-candidate-20261104/candidate-root'
ARCHIVE_NORTH_SHA = 'eb787cacde9c8d95c566273c2985260e26e3bab16a17aeaa73c1a5350325f9cc'
ARCHIVE_INGEST_SHA = '699a8b85191162c7784538923e63628c7a589870797bd873f19c75b3383cfe8d'
SPECS = {
    'ro-matrizes-2025': {
        'cache_sha': 'e7eaf4cb816d04556747481a6ce14a2ade3d93130a43a9c6e3b8d240f63470d6',
        'adapter_sha': '3b76e79a2e0ba9cd5b0697d26bd2704cc60c2339ff9a7ea0aff3cd9f27017df9',
        'report': 'var/jobs/ro-matrices-2025-integration-20261104/installation-report.json',
        'report_sha': 'ee5423b315ff3e5c3385427a5f90b9aa5039a369502f03e6b6ee7a5a04ab9397',
        'receipt': 'data/manifests/reconciliation/ro-matrizes-2025.json',
        'receipt_sha': '84afd2a481e924ff976556b1aaf18f3e27006c04b790a6aa74e5a0afe204ae1b',
        'expected': 393, 'pages': None,
    },
    'ro-matrizes-2026': {
        'cache_sha': 'e28171784ccb3562663a32bafb72912d34dbb9a84f428b3abff4630f22fde8a4',
        'adapter_sha': 'e6e2b4fe12a711d9c005d2ca883252a1b26970435a3eee61a3ea589f74b995be',
        'report': 'var/jobs/ro-matrices-2026-integration-20261104/installation-report.json',
        'report_sha': 'def338b536f03b7d15db9e679a24ed8df9a7eb17ef380fbf21e29e8d9ec8bc71',
        'receipt': 'data/manifests/reconciliation/ro-matrizes-2026.json',
        'receipt_sha': 'e1908b6d6553cca3bb16c8c77b36ce9cc8d169e112a601f26ab653dc8e04e7e5',
        'expected': 53, 'pages': None,
    },
    'ro-eletivas-2026': {
        'cache_sha': '38a371d1124b29cb8ba9358791655279d1a295187c27e00ee8efbd04611338a1',
        'adapter_sha': 'f3b473169381552f3b192ce957942493d918c1e185091ec1a9955d6f25af8b77',
        'report': 'var/jobs/ro-eletivas-p56-structured-fields-20261104/active-integration-report.json',
        'report_sha': '27b6a0471d64faad73571932f11f56db10a2e05870b14aecee035a9872291d3f',
        'prior_report': 'var/jobs/ro-eletivas-2026-p67-delta-integration-20261104/integration-report.json',
        'prior_report_sha': 'e492d17697f3abab5fa956419dc7b5533dfa51fe606bac60d06e3e11ccce8c84',
        'expected': 1060, 'pages': [56, 67],
    },
    'ro-rcem-2022': {
        'cache_sha': '6f0adf92db26e84feb392c043882cfe254840f54dc36cbd84132bc0eb8061517',
        'adapter_sha': 'a6ae34de74db85aac316c6568f4c1f3c6cf5bd41483a6ae5a05435af6d5be6a4',
        'report': 'var/jobs/ro-rcem-2022-p475-integration-20261104/integration-report.json',
        'report_sha': '924c9aafed99fc893ed0724728e1d9672497321f3cceb78d60c15a03cc8b3e58',
        'expected': 2138, 'pages': [475],
        'stable_id_port': [
            {'code': 'EM13CNT101', 'page': 475,
             'baseline_id': 'ca:ro-rcem-2022:7122c6d5d68e42fb36b6',
             'generated_id': 'ca:ro-rcem-2022:f66b2cf107f811af6c5b'},
            {'code': 'EM13CNT102', 'page': 475,
             'baseline_id': 'ca:ro-rcem-2022:c8e49e03125f27e79651',
             'generated_id': 'ca:ro-rcem-2022:21165c1991bd3865c0f9'},
        ],
    },
    'ro-educacao-digital-2026': {
        'cache_sha': '4ad567fd3a67ed4160d032e308d925b471c100ddafc4144ca9d927afe3d86ed5',
        'adapter_sha': '244252c9163f77d1665718b0a1e4af1a9d3516428b7ef2d7443d03c43e4772af',
        'report': 'var/jobs/ro-digital-2026-delta-integration-20261104/integration-report.json',
        'report_sha': 'b3b6c74b54f5ac3316989b7b0f46330d88819679ecde3933ed461d2daa9ba457',
        'expected': 887, 'pages': [109, 120],
    },
}


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def pinned(path, digest):
    path = Path(path)
    if not path.resolve().is_relative_to(ROOT) or sha(path) != digest:
        raise ValueError(f'Pinned input changed: {path}')
    return path


def dump(path, value):
    path = Path(path)
    if path.exists():
        raise ValueError(f'Immutable output already exists: {path}')
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def page(item):
    evidence = item.get('evidence') or []
    return evidence[0].get('page') if evidence else None


def stable(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def exact_equal(a, b):
    # Parse both serialized values with Decimal so bool != numeric and no float
    # coercion changes an outside-the-delta preservation decision.
    from json_exact_values import json_values_equal
    return json_values_equal(json.loads(stable(a), parse_float=Decimal),
                             json.loads(stable(b), parse_float=Decimal))


def preserve_history(old, new, sid, spec):
    if not old:
        return new
    result = copy.deepcopy(new)
    old_events = copy.deepcopy(old.get('review_events', []))
    events = list(old_events)
    for event in result.get('review_events', []):
        if not any(exact_equal(event, prior) for prior in events):
            events.append(copy.deepcopy(event))
    if not exact_equal(old, new):
        events.append({'actor_type': 'automated', 'actor_id': 'codex:common-base-ro-historical-port',
                       'method': 'pinned-20261104-cache-adapter-output-port/1',
                       'at': '2026-11-05T19:11:00+00:00',
                       'result': 'reviewed_historical_delta_materialized_no_current_runtime_claim',
                       'source_id': sid, 'integration_report_path': spec['report'],
                       'integration_report_sha256': spec['report_sha']})
    result['review_events'] = events
    return result


def without_events(item):
    result = copy.deepcopy(item)
    result.pop('review_events', None)
    return result


def check_references(items):
    by_id = {i['id']: i for i in items}
    if len(by_id) != len(items):
        raise ValueError('Duplicate staged record IDs')
    for item in items:
        seen = {item['id']}
        parent = item.get('parent_id')
        while parent:
            if parent not in by_id or parent in seen:
                raise ValueError(f'Invalid parent chain: {item["id"]}')
            seen.add(parent)
            parent = by_id[parent].get('parent_id')
        for field in ('structural_context_ids', 'structural_competency_ids'):
            if any(value not in by_id for value in item.get(field, [])):
                raise ValueError(f'Dangling {field}: {item["id"]}')


def link_input(path, work, resources):
    src = (ROOT / path).resolve()
    if not src.is_relative_to(ROOT) or not src.is_file():
        raise ValueError(f'Input escapes workspace or is absent: {path}')
    target = work / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        os.link(src, target)
        resources.append({'path': str(target.relative_to(ROOT)), 'source_path': str(src.relative_to(ROOT)),
                          'sha256': sha(src), 'bytes': src.stat().st_size, 'mode': 'read-only-use-hardlink'})


def reference_inputs(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in ('ocr_reference_path', 'position_review_path') and isinstance(child, str):
                yield child
            yield from reference_inputs(child)
    elif isinstance(value, list):
        for child in value:
            yield from reference_inputs(child)


def read_baseline(path, sid):
    lines = path.read_bytes().splitlines(keepends=True)
    records = [json.loads(line) for line in lines]
    if any(item.get('source_id') != sid for item in records):
        raise ValueError(f'Foreign source in baseline: {sid}')
    if len({item['id'] for item in records}) != len(records):
        raise ValueError(f'Duplicate baseline IDs: {sid}')
    return records, {item['id']: line for item, line in zip(records, lines)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-dir', required=True)
    parser.add_argument('--output-dir', required=True)
    parser.add_argument('--preserve-generic-context', action='store_true',
                        help='Keep ECA page-context payloads on partial sources; retain historical alternatives in evidence.')
    args = parser.parse_args()
    out = Path(args.output_dir).resolve()
    baseline_dir = Path(args.baseline_dir).resolve()
    if not out.is_relative_to(ROOT) or not baseline_dir.is_relative_to(ROOT) or out.exists():
        raise ValueError('Use a fresh workspace output and workspace baseline directory')
    pinned(ARCHIVE / 'data/manifests/north.json', ARCHIVE_NORTH_SHA)
    pinned(ARCHIVE / 'pipeline/ingest.py', ARCHIVE_INGEST_SHA)
    archived_sources = {s['id']: s for s in json.loads((ARCHIVE / 'data/manifests/north.json').read_text())}
    baselines, raw_lines, sources, caches = {}, {}, {}, {}
    input_evidence = []
    # All immutable input checks precede output-tree allocation.
    for sid, spec in SPECS.items():
        source = copy.deepcopy(archived_sources[sid])
        cache_path = ROOT / 'data/extracted' / f'{source["sha256"]}-page-cell-v1.5.0.json'
        pinned(cache_path, spec['cache_sha'])
        pinned(ROOT / source['uncoded_items_path'], spec['adapter_sha'])
        pinned(ROOT / source['local_path'], source['sha256'])
        pinned(ROOT / spec['report'], spec['report_sha'])
        if spec.get('prior_report'):
            pinned(ROOT / spec['prior_report'], spec['prior_report_sha'])
        if spec.get('receipt'):
            pinned(ROOT / spec['receipt'], spec['receipt_sha'])
        baseline_path = baseline_dir / f'{sid}.jsonl'
        baselines[sid], raw_lines[sid] = read_baseline(baseline_path, sid)
        input_evidence.append({'source_id': sid, 'source_sha256': source['sha256'],
                               'baseline_path': str(baseline_path.relative_to(ROOT)),
                               'baseline_sha256': sha(baseline_path), **spec})
        sources[sid] = source
        caches[sid] = json.loads(cache_path.read_text())
    out.mkdir(parents=True)
    work = out / 'historical-runtime'
    (work / 'pipeline').mkdir(parents=True)
    resources = []
    for path in sorted((ARCHIVE / 'pipeline').glob('*.py')):
        target = work / 'pipeline' / path.name
        shutil.copyfile(path, target)
        resources.append({'path': str(target.relative_to(ROOT)), 'source_path': str(path.relative_to(ROOT)),
                          'sha256': sha(path), 'bytes': path.stat().st_size, 'mode': 'exact-parser-copy'})
    (work / 'data/manifests').mkdir(parents=True)
    dump(work / 'data/manifests/north.json', list(sources.values()))
    for sid, source in sources.items():
        for name in (source['local_path'], source['uncoded_items_path'],
                     f'data/extracted/{source["sha256"]}-page-cell-v1.5.0.json',
                     f'data/extracted/{source["sha256"]}-page-cell-v1.5.0.json.sha256'):
            link_input(name, work, resources)
        for name in set(reference_inputs(source)) | set(reference_inputs(caches[sid])) | set(reference_inputs(json.loads((ROOT / source['uncoded_items_path']).read_text()))):
            link_input(name, work, resources)
    # Import only the archived parser and its archived modules. No extract_pdf,
    # write_extraction_cache, write_publication or database method is invoked.
    sys.path.insert(0, str(work / 'pipeline'))
    sys.path.append(str(ROOT / 'pipeline'))
    archived_ingest = importlib.import_module('ingest')
    parser_snapshot = archived_ingest.parser_fingerprint()
    runtime = archived_ingest.runtime_identity()
    reports = []
    for sid, source in sources.items():
        spec = SPECS[sid]
        source['manifest_path'] = 'data/manifests/north.json'
        cache = copy.deepcopy(caches[sid])
        if (cache['parser_fingerprint'] != archived_ingest.parser_fingerprint(source)
                or cache['extraction_config_sha256'] != archived_ingest.extraction_config_hash(source)
                or cache['runtime'] != runtime or cache.get('ocr_pending')
                or len(cache['pages']) != cache['document_page_count']):
            raise ValueError(f'Historical runtime/cache provenance is incompatible: {sid}')
        source['extraction'] = {
            'revision': cache['extraction_revision'],
            **{field: cache.get(field) for field in ('page_count', 'code_mentions', 'coded_items',
                                                    'reconciliation_status', 'extraction_config_sha256',
                                                    'parser_fingerprint', 'runtime', 'ocr_pending', 'quality')},
        }
        validation_errors = []
        adapted = archived_ingest.source_uncoded_items([source], {sid: cache}, validation_errors)
        if validation_errors:
            raise ValueError(f'Historical adapter verification failed: {sid}: {validation_errors[:3]}')
        generated = archived_ingest.finalize_items(cache['items'] + adapted, [source])
        generated = archived_ingest.attach_hierarchy(generated, [source])
        if len(generated) != spec['expected']:
            raise ValueError(f'Historical record count differs: {sid}: {len(generated)} != {spec["expected"]}')
        old_by_id = {i['id']: i for i in baselines[sid]}
        identity_ports = []
        for binding in spec.get('stable_id_port', []):
            originals = [i for i in baselines[sid] if i.get('code') == binding['code'] and page(i) == binding['page']]
            replacements = [i for i in generated if i.get('code') == binding['code'] and page(i) == binding['page']]
            if (len(originals) != 1 or len(replacements) != 1
                    or originals[0]['id'] != binding['baseline_id']
                    or replacements[0]['id'] != binding['generated_id']
                    or originals[0]['source_id'] != replacements[0]['source_id']
                    or originals[0]['uf'] != replacements[0]['uf']):
                raise ValueError('Historical identity port is ambiguous or its pinned identifiers changed')
            replacements[0]['id'] = binding['baseline_id']
            identity_ports.append({**binding, 'output_id': binding['baseline_id'],
                                   'method': 'one-to-one-source-code-physical-page-stable-id-port/1',
                                   'rationale': 'The reviewed layout fixes the same printed skill. Preserve its existing publication identifier and dependent relations; retain the newly generated identifier as evidence.'})
        remap = {entry['generated_id']: entry['baseline_id'] for entry in identity_ports}
        for item in generated:
            if item.get('parent_id') in remap:
                item['parent_id'] = remap[item['parent_id']]
            for field in ('structural_context_ids', 'structural_competency_ids'):
                if field in item:
                    item[field] = [remap.get(value, value) for value in item[field]]
        gen_by_id = {i['id']: i for i in generated}
        if spec['pages'] is None:
            selected = generated
        else:
            selected = [i for i in baselines[sid] if page(i) not in spec['pages']]
            selected.extend(i for i in generated if page(i) in spec['pages'])
        reconstruction_events = []
        context_alternatives = []
        reduced = []
        for item in selected:
            old = old_by_id.get(item['id'])
            if old is not None and exact_equal(without_events(old), without_events(item)):
                if not exact_equal(old.get('review_events', []), item.get('review_events', [])):
                    reconstruction_events.append({'item_id': item['id'],
                                                  'baseline_review_events': old.get('review_events', []),
                                                  'historical_reconstructed_review_events': item.get('review_events', [])})
                reduced.append(copy.deepcopy(old))
            elif (args.preserve_generic_context and spec['pages'] is not None and old is not None
                  and old.get('kind') == item.get('kind') == 'secao_normativa'
                  and not item.get('document_specific_adapter')):
                context_alternatives.append({'item_id': item['id'], 'page': page(item),
                                             'baseline_preserved': old, 'historical_alternative': item,
                                             'reason': 'Page-level generic context changes are retained for review; reviewed skill delta does not require replacing historical context.'})
                reduced.append(copy.deepcopy(old))
            else:
                reduced.append(item)
        selected = reduced
        selected = [preserve_history(old_by_id.get(i['id']), i, sid, spec) if i['id'] not in raw_lines[sid]
                    or not exact_equal(old_by_id[i['id']], i) else copy.deepcopy(old_by_id[i['id']]) for i in selected]
        check_references(selected)
        final_by_id = {i['id']: i for i in selected}
        removed = sorted(set(old_by_id) - set(final_by_id))
        added = sorted(set(final_by_id) - set(old_by_id))
        changed = sorted(k for k in set(old_by_id) & set(final_by_id) if not exact_equal(old_by_id[k], final_by_id[k]))
        if spec['pages'] is not None and any(page(i) not in spec['pages'] for i in selected if i['id'] in added + changed):
            raise ValueError('Change outside reviewed pages')
        if spec['pages'] is not None and any(page(old_by_id[k]) not in spec['pages'] for k in removed):
            raise ValueError('Removal outside reviewed pages')
        directory = out / sid
        directory.mkdir()
        output_items = directory / 'items.jsonl'
        untouched_digest = hashlib.sha256()
        untouched_count = 0
        with output_items.open('xb') as stream:
            for item in selected:
                if item['id'] in raw_lines[sid] and exact_equal(old_by_id[item['id']], item):
                    line = raw_lines[sid][item['id']]
                    untouched_digest.update(line)
                    untouched_count += 1
                else:
                    line = stable(item) + b'\n'
                stream.write(line)
        dump(directory / 'source.json', source)
        dump(directory / 'reconstruction-review-events.json', reconstruction_events)
        dump(directory / 'generated-context-alternatives.json', context_alternatives)
        # Samples are source-local additions only. The national integrator must
        # remove samples whose referenced payload changed and revalidate scope
        # coverage; these do not assert progressive or SourceWhole acceptance.
        samples = archived_ingest.stratified_samples(selected, {sid: cache}, [source])
        dump(directory / 'samples.json', samples)
        item_changes = [{'item_id': k, 'operation': 'remove', 'page': page(old_by_id[k]),
                         'before_sha256': hashlib.sha256(stable(old_by_id[k])).hexdigest()} for k in removed]
        item_changes += [{'item_id': k, 'operation': 'add', 'page': page(final_by_id[k]),
                          'after_sha256': hashlib.sha256(stable(final_by_id[k])).hexdigest()} for k in added]
        item_changes += [{'item_id': k, 'operation': 'replace', 'page': page(final_by_id[k]),
                          'before_sha256': hashlib.sha256(stable(old_by_id[k])).hexdigest(),
                          'after_sha256': hashlib.sha256(stable(final_by_id[k])).hexdigest(),
                          'changed_fields': sorted(field for field in set(old_by_id[k]) | set(final_by_id[k])
                                                   if not exact_equal(old_by_id[k].get(field), final_by_id[k].get(field)))} for k in changed]
        report = {'source_id': sid, 'baseline_count': len(baselines[sid]), 'generated_historical_count': len(generated),
                  'staged_count': len(selected), 'removed': len(removed), 'added': len(added), 'changed': len(changed),
                  'outside_reviewed_pages_preserved_byte_for_byte': spec['pages'] is not None,
                  'untouched_count': untouched_count, 'untouched_jsonl_sha256': untouched_digest.hexdigest(),
                  'items_path': str(output_items.relative_to(ROOT)), 'items_sha256': sha(output_items),
                  'source_path': str((directory / 'source.json').relative_to(ROOT)), 'source_sha256': sha(directory / 'source.json'),
                  'samples_path': str((directory / 'samples.json').relative_to(ROOT)), 'samples_sha256': sha(directory / 'samples.json'),
                  'sample_count': len(samples), 'sample_literal_failures': sum(not s.get('literal_text_in_page') for s in samples),
                  'item_changes': item_changes, 'provenance': next(i for i in input_evidence if i['source_id'] == sid),
                  'historical_parser_sha256': parser_snapshot['sha256'], 'historical_runtime': runtime,
                  'current_runtime_acceptance': False, 'uf_ready_claimed': False,
                  'stable_identity_ports': identity_ports,
                  'reconstruction_event_differences_retained_as_evidence': len(reconstruction_events),
                  'reconstruction_review_events_path': str((directory / 'reconstruction-review-events.json').relative_to(ROOT)),
                  'reconstruction_review_events_sha256': sha(directory / 'reconstruction-review-events.json'),
                  'generic_context_baseline_preserved_count': len(context_alternatives),
                  'generated_context_alternatives_path': str((directory / 'generated-context-alternatives.json').relative_to(ROOT)),
                  'generated_context_alternatives_sha256': sha(directory / 'generated-context-alternatives.json'),
                  'limitations': ['Only reviewed pages are integrated for partial sources.',
                                 'Historical finalizer and cache provenance; current parser/cache compatibility is not claimed.',
                                 'Source-local samples require national scope-binding verification.',
                                 'Relations are intentionally untouched; removed IDs require integrator dangling-relation checks.']}
        dump(directory / 'report.json', report)
        reports.append(report)
    dump(out / 'resources.json', resources)
    summary = {'report_type': 'common-base-ro-historical-delta-stage/1', 'sources': reports,
               'input_evidence': input_evidence, 'archived_north_sha256': ARCHIVE_NORTH_SHA,
               'archive_path': str(ARCHIVE.relative_to(ROOT)), 'parser_fingerprint': parser_snapshot,
               'runtime': runtime, 'source_snapshots_only': True, 'database_or_extraction_or_publication': False}
    dump(out / 'report.json', summary)
    print(json.dumps({'report_path': str((out / 'report.json').relative_to(ROOT)),
                      'sources': [{'source_id': r['source_id'], 'before': r['baseline_count'], 'after': r['staged_count'],
                                   'removed': r['removed'], 'added': r['added'], 'changed': r['changed']} for r in reports]}, indent=2))


if __name__ == '__main__':
    main()
