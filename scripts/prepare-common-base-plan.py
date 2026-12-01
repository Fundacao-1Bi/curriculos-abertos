#!/usr/bin/env python3
"""Prepare the pinned, reviewed 2026-11-05 union; never writes a publication.

Run only after the source stages have completed. Relation staging is a bounded
read of the base relation shards, admitted serially by the integration owner.
"""
import argparse
from collections import Counter
import copy
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('composer', ROOT / 'scripts/compose-common-base.py')
c = importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
BASE = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/snapshot.manifest.json'
BASE_SHA = 'b63fa9b66d396a9c07ff69cfd617cafc20035abe004392252501ac9796ad6952'


def hash_file(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return c.parse(p.read_bytes())
def rel(p): return str(p.resolve().relative_to(ROOT))
def pin(p): return {'path': rel(p), 'sha256': hash_file(p)}
def save(p, obj):
    with p.open('xb') as f: f.write(c.canonical(obj) + b'\n')
    return pin(p)


def load_catalog(root):
    """Read exact catalogue JSON values without importing the extraction runtime."""
    result, raw_sources = {}, {}
    for path in sorted((root / 'data/manifests').glob('*.json')):
        value = read(path)
        rows = value if isinstance(value, list) else value.get('sources', [])
        if not isinstance(rows, list):
            continue
        for source in rows:
            if not isinstance(source, dict) or not source.get('id'):
                continue
            normalized = dict(source, manifest_path=str(path.relative_to(root)))
            old = raw_sources.get(source['id'])
            if old is not None and not c.same(old, source):
                raise ValueError('Conflicting catalogue source: ' + source['id'])
            raw_sources[source['id']] = source
            result[source['id']] = normalized
    return result


def coverage_scope(rows, initial):
    scope = set(initial)
    while True:
        expanded = scope | {sid for row in rows if set(row.get('source_ids', [])) & scope for sid in row.get('source_ids', [])}
        if expanded == scope:
            return scope
        scope = expanded


def sample_key(sample):
    return c.canonical([sample.get(k) for k in ('uf', 'stage', 'component', 'item_id')])


def sample_anchor(sample, item, source):
    if not isinstance(item, dict) or not isinstance(source, dict):
        return False
    if any(sample.get(k) != item.get(v) for k, v in [('item_id', 'id'), ('source_id', 'source_id'), ('uf', 'uf'), ('code', 'code')]):
        return False
    if ('code' not in sample or sample.get('artifact_sha256') != source.get('sha256')
            or type(sample.get('page')) is not int or sample['page'] < 1
            or type(sample.get('literal_text_in_page')) is not bool):
        return False
    if 'text' in sample and sample['text'] != item.get('text'):
        return False
    if 'text_sha256' in sample and sample['text_sha256'] != c.sha(item.get('text', '').encode()):
        return False
    if not any(e.get('source_id') == sample['source_id'] and e.get('page') == sample['page'] for e in item.get('evidence', [])):
        return False
    positions = [p for p in item.get('positions', []) if p.get('stage') == sample.get('stage')
                 and (p.get('component') or p.get('area') or None) == sample.get('component')]
    if not positions:
        return False
    if 'position' in sample and (not isinstance(sample['position'], list) or not sample['position']
                                 or not all(any(c.same(p, current) for current in positions) for p in sample['position'])):
        return False
    if 'positions' in sample and not c.same(sample['positions'], item.get('positions')):
        return False
    if 'evidence' in sample and not c.same(sample['evidence'], item.get('evidence')):
        return False
    if sample.get('year_stratum') is not None and not any(sample['year_stratum'] in p.get('years', []) for p in positions):
        return False
    return True


def merge_samples(old_samples, new_samples, before, after, old_source, new_source):
    """Keep unchanged bound evidence; archive invalidations and conflicting drafts."""
    before = {r['id']: r for r in before}
    after = {r['id']: r for r in after}
    merged, by_key, invalidated, alternatives = [], {}, [], []
    seen_old = set()
    fields = ('id', 'source_id', 'uf', 'kind', 'text', 'code', 'positions', 'evidence')
    for sample in old_samples:
        key, ident = sample_key(sample), sample.get('item_id')
        if key in seen_old:
            raise ValueError('Duplicate historical sample key')
        seen_old.add(key)
        old, new = before.get(ident), after.get(ident)
        reason = ('item_removed' if new is None else 'base_item_missing' if old is None
                  else 'documentary_payload_changed' if any(not c.same(old.get(k), new.get(k)) for k in fields)
                  else 'historical_anchor_not_bound' if not sample_anchor(sample, old, old_source)
                  else 'successor_anchor_not_bound' if not sample_anchor(sample, new, new_source) else None)
        if reason:
            invalidated.append({'sample': sample, 'reason': reason})
            continue
        merged.append(sample)
        by_key[key] = sample
    preserved_count = len(merged)
    new_count = 0
    for sample in new_samples:
        if not sample_anchor(sample, after.get(sample.get('item_id')), new_source):
            raise ValueError('Staged sample is not bound to source/item/page/position: ' + str(sample.get('item_id')))
        key = sample_key(sample)
        previous = by_key.get(key)
        if previous is not None:
            if not c.same(previous, sample):
                alternatives.append({'sample': sample, 'preserved_sample': previous,
                                     'reason': 'same_item_stratum_alternative_preserved_without_overwriting_existing_evidence'})
            continue
        merged.append(sample)
        by_key[key] = sample
        new_count += 1
    return merged, {'preserved_count': preserved_count, 'new_count': new_count, 'final_count': len(merged),
                    'invalidated': invalidated, 'alternatives': alternatives,
                    'policy': 'Exact Decimal documentary fields and full anchors; valid historical samples win conflicts; alternatives and invalidations retained.'}


def removable_relation(relation, removed_ids, known_local_ids=None):
    """Only remove a false-source mapping, never another valid source member."""
    if not any(m.get('item_id') in removed_ids for m in relation.get('members', [])):
        return False
    valid_sources = [m for m in relation.get('members', []) if m.get('role') == 'source' and m.get('item_id') not in removed_ids]
    valid_known_local = [m for m in relation.get('members', []) if m.get('item_id') in (known_local_ids or set()) and m.get('item_id') not in removed_ids]
    if valid_sources or valid_known_local:
        raise ValueError('Removed item shares relation with valid local members; review relation: ' + relation['id'])
    return True


def grouped_relation_correction(relation, removed_ids, before_items, after_items, base_sources, candidate_sources, *, at):
    """Explicitly port the documented code-rule grouping used by relations_for.

    The original group ID depends on source/rule/national target/type, rather
    than source members. Removing a reviewed false member therefore preserves
    that ID while keeping every valid member and rebuilding literal evidence.
    Unsupported relation methods or changed rule semantics fail closed.
    """
    affected = [m for m in relation.get('members', []) if m.get('item_id') in removed_ids]
    if not affected:
        return relation, None
    if relation.get('method') != 'documented-code-rules-v1.2.0':
        raise ValueError('Valid grouped members require a supported documented-code-rules method: ' + relation['id'])
    source_members = [m for m in relation.get('members', []) if m.get('role') == 'source']
    targets = [m for m in relation.get('members', []) if m.get('role') == 'target']
    if (len(targets) != 1 or targets[0].get('scope') != 'national reference item'
            or not source_members or len(source_members) + len(targets) != len(relation['members'])
            or any(m.get('role') != 'source' for m in affected)):
        raise ValueError('Unsupported grouped relation roles/targets: ' + relation['id'])
    old_source_rows = [before_items.get(m['item_id']) for m in source_members]
    if any(not isinstance(i, dict) for i in old_source_rows):
        raise ValueError('Grouped source member is outside exact staged preimages')
    source_ids = {i['source_id'] for i in old_source_rows}
    if len(source_ids) != 1:
        raise ValueError('Grouped source members must have the same source')
    sid = next(iter(source_ids))
    old_source, new_source = base_sources[sid], candidate_sources[sid]
    if old_source.get('uf') == 'BR' or new_source.get('uf') != old_source.get('uf'):
        raise ValueError('Grouped source identity changed')
    rule_id, relation_type = relation.get('rule_id'), relation.get('relation_type')
    if not isinstance(rule_id, str) or not isinstance(relation_type, str):
        raise ValueError('Grouped rule/type missing')
    key = '|'.join((sid, rule_id, targets[0]['item_id'], relation_type))
    if relation['id'] != 'ca:relation:' + hashlib.sha256(key.encode()).hexdigest()[:24]:
        raise ValueError('Grouped relation ID is not the original source/rule/target/type derivation')
    surviving = [m for m in source_members if m['item_id'] not in removed_ids]
    current_items = [after_items.get(m['item_id']) for m in surviving]
    if any(not isinstance(i, dict) or i.get('source_id') != sid for i in current_items):
        raise ValueError('Surviving group member is missing or changed source')
    for m, item in zip(surviving, current_items):
        if item.get('code') != before_items[m['item_id']].get('code'):
            raise ValueError('Surviving group member code changed without a new relation proof')
    if rule_id == 'literal-national-code':
        if (relation_type != 'referencia_nacional' or relation.get('origin') != 'declaracao_fonte'
                or relation.get('technical_validation_status') != 'literal_code_checked'):
            raise ValueError('Literal group relation semantics changed')
        codes = {item.get('code') for item in old_source_rows + current_items}
        if len(codes) != 1 or not next(iter(codes)):
            raise ValueError('Literal group codes are not identical')
        evidence = copy.deepcopy(current_items[0]['evidence']) if current_items else []
    else:
        old_rules = [r for r in old_source.get('code_rules', []) if r.get('id') == rule_id]
        new_rules = [r for r in new_source.get('code_rules', []) if r.get('id') == rule_id]
        if len(old_rules) != 1 or len(new_rules) != 1 or not c.same(old_rules[0], new_rules[0]):
            raise ValueError('Grouped code rule is missing or changed')
        rule = old_rules[0]
        if (rule.get('mapping_allowed') is False or not rule.get('national_code_group') or not rule.get('evidence')
                or relation_type != rule.get('relation_type', 'relacao_generica')
                or relation.get('origin') != 'regra_fonte'
                or relation.get('technical_validation_status') != 'documented_source_rule_applied'):
            raise ValueError('Unsupported grouped code-rule semantics')
        pattern = rule.get('pattern', '')
        if not pattern or len(pattern) > 500:
            raise ValueError('Invalid grouped code rule pattern')
        national_codes = set()
        for item in old_source_rows + current_items:
            match = re.fullmatch(pattern, item.get('code') or '')
            if not match:
                raise ValueError('Grouped source code no longer matches its original rule')
            national_codes.add(match.group(int(rule['national_code_group'])))
        if len(national_codes) != 1:
            raise ValueError('Grouped source rule resolves different national targets')
        evidence = [copy.deepcopy(rule['evidence'])]
    if not surviving:
        return None, {'id': relation['id'], 'operation': 'delete_empty_documented_group',
                      'before_payload_sha256': c.sha(c.canonical(relation)), 'before_payload': relation,
                      'removed_member_ids': sorted(m['item_id'] for m in affected),
                      'reason': 'No surviving source member remains after removal of reviewed false records'}
    if not evidence:
        raise ValueError('Surviving group evidence is absent')
    revised = copy.deepcopy(relation)
    revised['members'] = [copy.deepcopy(m) for m in relation['members'] if m['item_id'] not in removed_ids]
    revised['evidence'] = evidence
    history = revised.get('review_events', [])
    if not isinstance(history, list):
        raise ValueError('Grouped relation review history is invalid')
    revised['review_events'] = history + [{'actor_type': 'automated', 'actor_id': 'curriculos-abertos:common-base-integrator-20261105',
        'at': at, 'method': 'common-base-reviewed-false-group-member-removal/1',
        'result': 'documented_group_preserved_with_only_reviewed_false_members_removed',
        'before_payload_sha256': c.sha(c.canonical(relation)),
        'removed_member_ids': sorted(m['item_id'] for m in affected),
        'evidence_rebound_to': current_items[0]['id'] if rule_id == 'literal-national-code' else rule_id}]
    return revised, {'id': relation['id'], 'operation': 'remove_false_group_members',
        'id_preserved': True, 'id_derivation_input': key, 'id_derivation_algorithm': 'ca:relation:+sha256(source|rule|national_target|relation_type)[:24]',
        'before_payload_sha256': c.sha(c.canonical(relation)), 'after_payload_sha256': c.sha(c.canonical(revised)),
        'before_payload': relation, 'after_payload': revised,
        'removed_member_ids': sorted(m['item_id'] for m in affected),
        'surviving_source_member_ids': [m['item_id'] for m in surviving],
        'reason': 'Original documented grouping rule depends on source/rule/target/type, not the source member set'}


def invalidate_coverage(row, affected_scope):
    affected = set(row.get('source_ids', [])) & set(affected_scope)
    if not affected:
        return row
    if row.get('uf') == 'SP':
        raise ValueError('SP coverage is outside this composition delta')
    historical_keys = ['ready', 'reconciled', 'whole_source_reconciliation_complete', 'whole_sources_reconciled',
                       'whole_sources_pending', 'reconciled_parts', 'reconciled_parts_count', 'coverage_revalidation']
    row['historical_reconciliation_before_common_base'] = {
        'base_manifest_sha256': BASE_SHA, 'source_ids_requiring_revalidation': sorted(affected),
        'fields': {key: copy.deepcopy(row[key]) for key in historical_keys if key in row},
        'annotation': 'Historical snapshot only; processed/expected parts remain inventory metadata, not a current receipt.'}
    row.update(ready=False, reconciled=False, national_release_ready=False,
               whole_source_reconciliation_complete=False,
               editorial_completeness='pending_revalidation', mapping_coverage='pending_revalidation_after_source_update')
    row['whole_sources_reconciled'] = [sid for sid in row.get('whole_sources_reconciled', []) if sid not in affected]
    row['whole_sources_pending'] = list(dict.fromkeys(row.get('whole_sources_pending', []) + sorted(affected)))
    pending_parts = [p for p in row.get('reconciled_parts', []) if p.get('source_id') in affected]
    row['reconciled_parts'] = [p for p in row.get('reconciled_parts', []) if p.get('source_id') not in affected]
    row['reconciled_parts_count'] = len(row['reconciled_parts'])
    row['pending_reconciliation_parts'] = row.get('pending_reconciliation_parts', []) + [
        dict(copy.deepcopy(p), pending_reason='common_base_current_revalidation_required') for p in pending_parts]
    row['pending_reconciliation_parts_count'] = len(row['pending_reconciliation_parts'])
    issues = copy.deepcopy(row.get('reconciliation_issues', []))
    for sid in sorted(affected):
        issue = {'source_id': sid, 'issue': 'common_base_current_revalidation_required'}
        if not any(c.same(issue, existing) for existing in issues):
            issues.append(issue)
    row['reconciliation_issues'] = issues
    row['pending'] = list(dict.fromkeys(row.get('pending', []) + ['Atualização de fonte exige nova reconciliação documental deste recorte.']))
    row['coverage_revalidation'] = {'ready': False, 'issues': ['common_base_current_revalidation_required'], 'method': 'reviewed source-delta composition; current gate is separate'}
    return row


def source_baseline(run, es_dir, sid, source_report, lineage):
    before_info = lineage['source_preimages'].get(sid)
    if not isinstance(before_info, dict):
        raise ValueError('Missing independent ECA preimage: ' + sid)
    candidates = [run / 'source-baselines' / (sid + '.jsonl'), es_dir / 'source-baselines' / (sid + '.jsonl')]
    if source_report.get('baseline_path'):
        staged = (ROOT / source_report['baseline_path']).resolve()
        if not staged.is_relative_to(ROOT):
            raise ValueError('Staged baseline escapes workspace')
        candidates.insert(0, staged)
    baseline = next((p for p in candidates if p.is_file()), None)
    if baseline is None or hash_file(baseline) != before_info['jsonl_sha256']:
        raise ValueError('Complete ECA preimage checksum mismatch: ' + sid)
    if source_report.get('baseline_sha256') and hash_file(baseline) != source_report['baseline_sha256']:
        raise ValueError('Stage baseline checksum mismatch: ' + sid)
    rows = [c.parse(line) for line in baseline.read_bytes().splitlines()]
    if len(rows) != before_info['count']:
        raise ValueError('Complete ECA preimage count mismatch: ' + sid)
    return baseline, rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--run-dir', required=True)
    ap.add_argument('--sp-refresh', required=True)
    ap.add_argument('--prepared-dir-label', help='New immutable preparation suffix, e.g. r2; preserves any previous partial directory')
    args = ap.parse_args()
    if args.prepared_dir_label and not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', args.prepared_dir_label):
        raise ValueError('Invalid prepared directory label')
    run = (ROOT / args.run_dir).resolve(); assert run.is_relative_to(ROOT) and run.is_dir()
    prepared = run / ('prepared-plan' + ('-' + args.prepared_dir_label if args.prepared_dir_label else ''))
    base_path = ROOT / BASE; assert hash_file(base_path) == BASE_SHA
    base = read(base_path); sources = {s['id']: s for s in base['sources']}
    lineage = read(run / 'ca41-eca-lineage.json'); assert lineage['outside_sp_preserved']
    sp_refresh = (ROOT / args.sp_refresh).resolve(); assert sp_refresh.is_relative_to(ROOT)
    sp_admission = sp_refresh / 'revalidation-admission.json'
    if not sp_admission.exists(): sp_admission = sp_refresh / 'result.json'
    assert read(sp_admission)['passed'] is True, 'SP refresh/admission must pass; original result is retained unchanged'
    to_dir = run / 'staged-to'; ro_dir = run / 'staged-ro-v2'; es_dir = run / 'staged-es-v3'
    assert read(ro_dir / 'report.json')['sources']
    assert (es_dir / 'report.json').exists()
    target_dirs = {'to-dct-ei': to_dir}
    target_dirs.update({p.name: p for p in ro_dir.iterdir() if p.is_dir() and (p / 'items.jsonl').is_file()})
    target_dirs.update({p.name: p for p in es_dir.iterdir() if p.is_dir() and (p / 'items.jsonl').is_file()})
    assert len(target_dirs) == 12, sorted(target_dirs)
    assert not any(s.startswith('sp-') for s in target_dirs)
    prepared.mkdir(exist_ok=False)
    plan = {'version': 1, 'base': pin(base_path), 'ancestors': [pin(ROOT / 'data/bundles/ca-41c0553542d47d558786.manifest.json')],
            'actor_id': 'curriculos-abertos:common-base-integrator-20261105',
            'created_at': dt.datetime.now(dt.timezone.utc).isoformat(),
            'output_directory': 'data/bundles/common-base-20261105',
            'source_replacements': [], 'source_metadata': [], 'coverage_replacements': [],
            'sample_replacements': [], 'reconciliation_replacements': [], 'relation_replacements': [],
            'ancillary_inputs': [pin(run / 'ca41-eca-lineage.json'), pin(ro_dir / 'report.json'),
                                 pin(to_dir / 'report.json'), pin(es_dir / 'report.json'),
                                 pin(ROOT / 'docs/evidence/common-base-20261105/parallel-advances.json'),
                                 pin(sp_refresh / 'result.json')],
            'provenance': {'integration_owner': '/root', 'ca41_inherited_through': base['id'],
                           'sp_payloads': 'All 9071 accepted ECA records, relations, coverage and samples remain unchanged',
                           'historical_stages': ['RO reviewed 04/11 caches with historical pinned parser', 'ES reviewed 03/11 sidecars with historical pinned parser'],
                           'current_sp_refresh': rel(sp_refresh),
                           'pending_advances_inventory': 'docs/evidence/common-base-20261105/parallel-advances.json',
                           'national_acceptance': False}}
    if sp_admission != sp_refresh / 'result.json':
        plan['ancillary_inputs'].append(pin(sp_admission))
    plan['provenance']['sp_revalidation_admission'] = pin(sp_admission)
    # SP appraisal/status metadata is additive; extraction/scopes remain ECA.
    current = load_catalog(ROOT)
    metadata = {}
    for sid in sources:
        if sid.startswith('sp-'):
            revised = copy.deepcopy(sources[sid])
            for key in ('applicability_evidence', 'application_period', 'document_date', 'homologation_date', 'vigency_status', 'status'):
                if key in current[sid]: revised[key] = current[sid][key]
            metadata[sid] = revised
    baselines = {}
    for sid, directory in sorted(target_dirs.items()):
        source_report = read(directory / 'report.json')
        assert source_report.get('source_id') == sid
        for name, field in [('items.jsonl', 'items_sha256'), ('source.json', 'source_sha256'), ('samples.json', 'samples_sha256')]:
            expected = source_report.get(field) or source_report.get('outputs', {}).get(name)
            if expected is None or hash_file(directory / name) != expected:
                raise ValueError('Staged output changed from reviewed report: ' + sid + ': ' + name)
        plan['ancillary_inputs'].append(pin(directory / 'report.json'))
        source = read(directory / 'source.json'); assert source['id'] == sid
        metadata[sid] = source
        baseline, before = source_baseline(run, es_dir, sid, source_report, lineage)
        baselines[sid] = baseline
        after = [c.parse(line) for line in (directory / 'items.jsonl').read_bytes().splitlines()]
        plan['source_replacements'].append({'source_id': sid, **pin(directory / 'items.jsonl'), 'format': 'jsonl',
            'expected_before_count': len(before), 'expected_before_jsonl_sha256': hash_file(baseline)})
        old_samples = [s for s in base['verification']['samples'] if s.get('source_id') == sid]
        merged_samples, sample_decisions = merge_samples(old_samples, read(directory / 'samples.json'), before, after, sources[sid], source)
        samples_pin = save(prepared / (sid + '-samples.json'), merged_samples)
        decisions_pin = save(prepared / (sid + '-sample-decisions.json'), sample_decisions)
        plan['ancillary_inputs'].extend([pin(directory / 'samples.json'), decisions_pin])
        plan['sample_replacements'].append({'source_id': sid, **samples_pin,
                                           'preimage_sha256': c.sha(c.canonical(old_samples))})
        # Reconciliation reports describe this composition's actual state;
        # historical receipts and independent bindings remain pinned inputs.
        old_recon = [s for s in base.get('source_reconciliation', []) if s.get('source_id') == sid]
        identity = {key: old_recon[0][key] for key in ('source_id', 'artifact_sha256', 'extraction_revision')
                    if old_recon and key in old_recon[0]}
        replacement_recon = [{**identity, 'source_id': sid, 'own_source_reconciled': False,
                              'whole_source_reconciled': False,
                              'issues': [{'issue': 'common_base_current_revalidation_required'}],
                              'staged_report': pin(directory / 'report.json') if (directory / 'report.json').exists() else pin(to_dir / 'report.json'),
                              'source_item_count': len(after), 'historical_evidence_preserved': True,
                              'historical_reconciliation_reports': copy.deepcopy(old_recon)}]
        ref = save(prepared / (sid + '-reconciliation.json'), replacement_recon)
        plan['reconciliation_replacements'].append({'source_id': sid, **ref, 'preimage_sha256': c.sha(c.canonical(old_recon))})
    # Carry documented catalog classifications, dependencies and critical
    # findings without changing unrelated extraction configuration/payloads.
    for sid in sources:
        if sid in metadata: continue
        revised = copy.deepcopy(sources[sid])
        for key in ('critical_errors', 'delivery_role', 'expected_related_documents'):
            if key in current.get(sid, {}) and not c.same(current[sid][key], revised.get(key)):
                revised[key] = current[sid][key]
        if not c.same(sources[sid], revised): metadata[sid] = revised
    for sid, value in sorted(metadata.items()):
        ref = save(prepared / (sid + '-source.json'), value)
        plan['source_metadata'].append({'source_id': sid, 'preimage_sha256': c.sha(c.canonical(sources[sid])),
                                       'value_path': ref['path'], 'value_sha256': ref['sha256']})
    # Coverage is a conservative composition snapshot. Keep every non-target
    # field/row, but invalidate affected rows and update exact local counts.
    scope = set(target_dirs)
    selected = [r for r in base['coverage'] if set(r.get('source_ids', [])) & scope]
    complete_scope = coverage_scope(base['coverage'], scope)
    before_items = []; after_items = []
    for sid, directory in target_dirs.items():
        baseline = baselines[sid]
        before_items.extend(c.parse(line) for line in baseline.read_bytes().splitlines())
        after_items.extend(c.parse(line) for line in (directory / 'items.jsonl').read_bytes().splitlines())
    # Include co-owning coverage rows unchanged so the scope is complete.
    selected = [r for r in base['coverage'] if set(r.get('source_ids', [])) & complete_scope]
    revised_rows = copy.deepcopy(selected)
    def matches(item, row):
        return item['source_id'] in set(row['source_ids']) and any(p.get('stage') == row['stage'] and
            (row.get('component') is None or p.get('component') == row['component'] or p.get('area') == row['component']) for p in item['positions'])
    for row in revised_rows:
        if not set(row['source_ids']) & scope: continue
        old = [i for i in before_items if matches(i, row)]; new = [i for i in after_items if matches(i, row)]
        row['item_count'] = row.get('item_count', 0) + len(new) - len(old)
        if 'items_with_evidence' in row: row['items_with_evidence'] += sum(bool(i.get('evidence')) for i in new) - sum(bool(i.get('evidence')) for i in old)
        kinds = Counter(row.get('learning_types', {})); kinds.subtract(Counter(i['kind'] for i in old)); kinds.update(Counter(i['kind'] for i in new))
        assert all(v >= 0 for v in kinds.values())
        row['learning_types'] = {k: v for k, v in sorted(kinds.items()) if v}
        invalidate_coverage(row, scope)
    ref = save(prepared / 'coverage.json', revised_rows)
    plan['coverage_replacements'].append({'source_ids': sorted(complete_scope), **ref, 'preimage_sha256': c.sha(c.canonical(selected))})
    # Remove only invalid links involving the explicitly reviewed false items.
    # All other relation JSONL rows, including cross-UF members, stay exact.
    removed = read(ro_dir / 'removed-items.json')
    if isinstance(removed, dict): removed = removed.get('items', removed.get('removed_items', []))
    removed_ids = {x['item_id'] if 'item_id' in x else x['id'] for x in removed}
    relation_scope = {x['source_id'] for x in removed}
    source_of = {i['id']: i['source_id'] for i in before_items}
    before_by_id = {i['id']: i for i in before_items}; after_by_id = {i['id']: i for i in after_items}
    candidate_sources = {**sources, **metadata}
    relation_before = hashlib.sha256(); kept = []; deleted = []; edited = []; count = 0
    for part in base['parts']:
        if part['kind'] != 'relations': continue
        path = ROOT / part['path']; assert hash_file(path) == part['sha256']
        with gzip.open(path, 'rb') as stream:
            for line in stream:
                relation = c.parse(line)
                member_sources = {source_of.get(m['item_id']) for m in relation['members']}
                evidence_sources = {e['source_id'] for e in relation['evidence']}
                if not (member_sources | evidence_sources) & relation_scope: continue
                count += 1; relation_before.update(line)
                if not any(m['item_id'] in removed_ids for m in relation['members']):
                    kept.append(line)
                    continue
                remaining_sources = [m for m in relation['members'] if m.get('role') == 'source' and m['item_id'] not in removed_ids]
                if remaining_sources:
                    revised, ledger = grouped_relation_correction(relation, removed_ids, before_by_id, after_by_id,
                                                                  sources, candidate_sources, at=plan['created_at'])
                    ledger['before_raw_jsonl_sha256'] = c.sha(line)
                    if revised is None:
                        deleted.append(ledger)
                    else:
                        kept.append(c.canonical(revised) + b'\n')
                        edited.append(ledger)
                elif removable_relation(relation, removed_ids, set(source_of)):
                    deleted.append({'id': relation['id'], 'reason': 'Reviewed false learning item removed; no surviving source member remains',
                                    'members': relation['members'], 'removed_member_ids': sorted(m['item_id'] for m in relation['members'] if m['item_id'] in removed_ids),
                                    'before_raw_jsonl_sha256': c.sha(line), 'before_payload_sha256': c.sha(c.canonical(relation)), 'before_payload': relation})
    rel_path = prepared / 'relations.jsonl'; rel_path.write_bytes(b''.join(kept))
    deleted_pin = save(prepared / 'removed-relations.json', deleted)
    edited_pin = save(prepared / 'edited-relations.json', edited)
    plan['ancillary_inputs'].extend([deleted_pin, edited_pin])
    plan['relation_replacements'].append({'source_ids': sorted(relation_scope), **pin(rel_path), 'format': 'jsonl',
                                         'expected_before_count': count, 'expected_before_jsonl_sha256': relation_before.hexdigest()})
    admission = save(prepared / 'admission.json', read(run / 'retention.json'))
    plan['execution'] = {'retention_path': admission['path'], 'retention_sha256': admission['sha256'],
                         'minimum_free_gib': 20, 'max_output_bytes': 1024**3}
    save(run / 'composition-plan.json', plan)
    print(json.dumps({'plan': rel(run / 'composition-plan.json'), 'target_sources': len(target_dirs), 'metadata_sources': len(metadata),
                      'relations_before': count, 'relations_removed': len(deleted), 'relations_edited': len(edited),
                      'prepared_directory': rel(prepared)}))


if __name__ == '__main__': main()
