#!/usr/bin/env python3
"""Build an inert SP EM core census with explicit, source-anchored later batches."""
from __future__ import annotations

import collections
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
BASE = ROOT / 'data/bundles/common-base-20261105/snapshot.manifest.json'
PDF = ROOT / 'data/raw/SP/sp-curriculo-em-isbn.pdf'
SOURCE_ID = 'sp-curriculo-em-isbn'
SOURCE_SHA = 'e4c262968644a78181a308af6dea4f7d06260e4c232b61548479fe69b4d2da04'
BASE_SHA = '03d3a7d990511079a1dfdf9aab9daf49446e3906bdd16a0437470c1302eaac55'
BASE_ID = 'ca-ded979edfd000badc9ec'
AUDIT = ROOT / 'docs/evidence/source-audit-sp-whole/sp-em'
PRIMARY = AUDIT / 'sp-em-primary-census.json'
RECEIPT = AUDIT / 'sp-curriculo-em-isbn-whole-source-receipt.json'
RECEIPT_VERIFY = AUDIT / 'sp-curriculo-em-isbn-whole-source-verification.json'
INDEPENDENT = AUDIT / 'sp-em-independent-verification.json'
SCOPE_MAP = OUT.parent / 'sp-em-progressive-common-base-20261105/census-scopes.json'
UNCODED = OUT.parent / 'sp-em-progressive-common-base-20261105/uncoded-reconciliation.json'
SAMPLE_INVENTORY = ROOT / 'docs/evidence/sp-ei-primary-review-20261105/legacy-sp-sample-inventory.json'
POLICY_PATH = 'docs/delivery-policy.md'

COMPONENTS = (
    'Ciências Humanas e Sociais Aplicadas',
    'Ciências da Natureza e suas Tecnologias',
    'Linguagens e suas Tecnologias',
    'Língua Portuguesa',
    'Matemática e suas Tecnologias',
)
FGB_COUNTS = {
    'Ciências Humanas e Sociais Aplicadas': 32,
    'Ciências da Natureza e suas Tecnologias': 26,
    'Linguagens e suas Tecnologias': 28,
    'Língua Portuguesa': 87,
    'Matemática e suas Tecnologias': 43,
}
COMPETENCY_UNITS = {
    'sp-curriculo-em-isbn:fgb-lgg:competencies': 'Linguagens e suas Tecnologias',
    'sp-curriculo-em-isbn:fgb-mat:competencies': 'Matemática e suas Tecnologias',
    'sp-curriculo-em-isbn:fgb-cnt:competencies': 'Ciências da Natureza e suas Tecnologias',
    'sp-curriculo-em-isbn:fgb-chs:competencies': 'Ciências Humanas e Sociais Aplicadas',
    'sp-curriculo-em-isbn:list:cnt-specific-competencies': 'Ciências da Natureza e suas Tecnologias',
}

sha = lambda data: hashlib.sha256(data).hexdigest()
canonical = lambda obj: json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                   separators=(',', ':')).encode('utf-8')
compact = lambda value: ' '.join(str(value).split())


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    proposal_path = OUT / 'em-progressive-core-census-delta-v5.json'
    report_path = OUT / 'em-focused-in-memory-gate-report-v5.json'
    if proposal_path.exists() or report_path.exists():
        raise SystemExit('immutable EM proposal outputs already exist')
    base_bytes, pdf_bytes = BASE.read_bytes(), PDF.read_bytes()
    primary_bytes, receipt_bytes = PRIMARY.read_bytes(), RECEIPT.read_bytes()
    if sha(base_bytes) != BASE_SHA or sha(pdf_bytes) != SOURCE_SHA:
        raise SystemExit('pinned common-base manifest or source PDF changed')
    if sha(primary_bytes) != 'c4c806d87847c17f97b71badb6a3d2300e1fe07e527cdafb7653f451cc1001ae':
        raise SystemExit('primary EM census changed')
    primary = json.loads(primary_bytes)
    receipt = json.loads(receipt_bytes)
    receipt_verification = read_json(RECEIPT_VERIFY)
    independent = read_json(INDEPENDENT)
    if (receipt.get('source_id') != SOURCE_ID or receipt.get('artifact_sha256') != SOURCE_SHA
            or receipt.get('pending_parts') or receipt.get('findings')
            or receipt_verification.get('receipt_sha256') != sha(receipt_bytes)
            or receipt_verification.get('production_incorporation_verified') is not False
            or independent.get('source_id') != SOURCE_ID
            or independent.get('artifact_sha256') != SOURCE_SHA
            or independent.get('passed') is not True
            or independent.get('problems')
            or independent.get('results', {}).get('C2_printed_labels', {}).get('pypdf') != 552
            or independent.get('results', {}).get('C2_printed_labels', {}).get('census') != 552
            or not independent.get('negative_probes')
            or not all(row.get('rejected') is True for row in independent['negative_probes'])):
        raise SystemExit('whole-source receipt or independent audit no longer verifies')

    sys.path.insert(0, str(ROOT / 'pipeline'))
    from release_check import read_checker_publication, load_sources
    from progressive_delivery import (_eligible_learning, _item_scopes, inspect_progressive,
                                      make_position_reviewer, make_typographic_reviewer)
    from progressive_literal_text import exact_source_excerpt, exact_sample_fragments
    from progressive_literal_attestation import verify_literal_attestation
    from progressive_ocr import verify_derived_ocr
    from ingest import evidence_check

    bundle = read_checker_publication(ROOT, BASE)
    inventory = load_sources()
    bsource = next((row for row in bundle['sources'] if row.get('id') == SOURCE_ID), None)
    isource = next((row for row in inventory if row.get('id') == SOURCE_ID), None)
    if (not bsource or not isource or bsource.get('sha256') != SOURCE_SHA
            or isource.get('sha256') != SOURCE_SHA):
        raise SystemExit('current EM source missing or changed in base/inventory')

    scope_map = read_json(SCOPE_MAP)
    uncoded = read_json(UNCODED)
    if (scope_map.get('candidate') != BASE_ID or scope_map.get('manifest_sha256') != BASE_SHA
            or scope_map.get('pdf_sha256') != SOURCE_SHA
            or uncoded.get('candidate') != BASE_ID or uncoded.get('manifest_sha256') != BASE_SHA
            or uncoded.get('artifact_sha256') != SOURCE_SHA):
        raise SystemExit('pre-existing source mapping was not built against the pinned base/source')

    current = {item['id']: item for item in bundle['items']
               if item.get('source_id') == SOURCE_ID and _eligible_learning(item)
               and any(scope[:2] == ('SP', 'EM') for scope in _item_scopes(item))}
    by_scope = {component: {item_id for item_id, item in current.items()
                            if ('SP', 'EM', component) in _item_scopes(item)}
                for component in COMPONENTS}
    by_scope[None] = {item_id for item_id, item in current.items()
                      if ('SP', 'EM', None) in _item_scopes(item)}
    if ({component: len(ids) for component, ids in by_scope.items() if component is not None}
            != {'Ciências Humanas e Sociais Aplicadas': 98,
                'Ciências da Natureza e suas Tecnologias': 92,
                'Linguagens e suas Tecnologias': 95,
                'Língua Portuguesa': 87,
                'Matemática e suas Tecnologias': 108}
            or len(by_scope[None]) != 106):
        raise SystemExit('candidate scope preimage counts differ from the current EM inventory')

    # Independently bind each printed source code label to one current item by
    # code, page, and locator geometry; then use the printed organizer column.
    labels = primary.get('labels', [])
    organizers = primary.get('organizers', [])
    labels_by_item = {}
    item_code_labels = collections.defaultdict(list)
    for item_id, item in current.items():
        if not item.get('code'):
            continue
        locators = [e for e in item.get('evidence', []) if isinstance(e, dict)
                    and e.get('source_id') == SOURCE_ID and e.get('evidence_role') == 'code_locator']
        if len(locators) != 1:
            raise SystemExit(f'code item has no unique primary locator: {item_id}')
        locator = locators[0]
        box = locator.get('bbox')
        if not isinstance(box, list) or len(box) != 4:
            raise SystemExit(f'code item locator has no valid geometry: {item_id}')
        midpoint = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        matches = []
        for label in labels:
            if label.get('page') != locator.get('page') or label.get('code') != item.get('code'):
                continue
            label_box = label.get('bbox')
            if (isinstance(label_box, list) and len(label_box) == 4
                    and box[0] - 1 <= (label_box[0] + label_box[2]) / 2 <= box[2] + 1
                    and box[1] - 1 <= (label_box[1] + label_box[3]) / 2 <= box[3] + 1):
                matches.append(label)
        if len(matches) != 1:
            raise SystemExit(f'printed label/record geometry is not unique: {item_id}')
        label = matches[0]
        owners = [org for org in organizers if org.get('pages', [0, 0])[0] <= label['page'] <= org.get('pages', [0, 0])[1]]
        if len(owners) != 1:
            raise SystemExit(f'printed code label has no unique organizer: {item_id}')
        binding = {**label, 'organizer_section': owners[0]['section'],
                   'organizer_pages': owners[0]['pages'], 'table': owners[0]['table'],
                   'column_caption': owners[0].get('column_captions', {}).get(str(label['column']))}
        labels_by_item[item_id] = binding
        item_code_labels[(binding['organizer_section'], label['column'])].append((item_id, binding))
    if len(labels_by_item) != 552:
        raise SystemExit(f'expected 552 unique primary code bindings, found {len(labels_by_item)}')

    # Verify the source's own distinction of LGG area skills from LP component
    # skills before splitting the mixed FGB table.
    with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
        p68, p72 = compact(pdf[67].get_text('text')), compact(pdf[71].get_text('text'))
        if 'LÍNGUA PORTUGUESA' not in p68 or 'habilidades da área' not in p72.casefold():
            raise SystemExit('primary source no longer establishes the LP/LGG scope distinction')

        page_cache = {}
        def literal_reviewer(item, candidate_source):
            try:
                pages = []
                for evidence in item.get('evidence', []):
                    page = evidence.get('page')
                    if type(page) is not int or not 1 <= page <= len(pdf):
                        return False
                    if page not in page_cache:
                        page_cache[page] = pdf[page - 1].get_text('text')
                    pages.append({'page': page, 'text': page_cache[page]})
                extracted = {'source_id': candidate_source['id'], 'sha256': candidate_source['sha256'],
                             'pages': pages, 'source_text_decoding': candidate_source.get('glyph_replacements', []),
                             'source_native_text_order': candidate_source.get('native_text_order'),
                             'source_native_text_order_pages': candidate_source.get('native_text_order_pages')}
                if not evidence_check(item, extracted, pdf):
                    return False
                by_page = {row['page']: row['text'] for row in pages}
                return all(exact_source_excerpt(e, by_page.get(e.get('page')), pdf)
                           for e in item.get('evidence', []) if isinstance(e, dict))
            except Exception:
                return False

        def evidence_reviewer(candidate_source, unit):
            if candidate_source.get('id') != SOURCE_ID or candidate_source.get('sha256') != SOURCE_SHA:
                return False
            page_no = unit.get('evidence_page')
            anchor = unit.get('primary_position_anchor')
            if type(page_no) is not int or not 1 <= page_no <= len(pdf) or not isinstance(anchor, dict):
                return False
            text = compact(pdf[page_no - 1].get_text('text'))
            if compact(unit.get('excerpt')).casefold() not in text.casefold():
                return False
            if anchor.get('source_id') != SOURCE_ID or anchor.get('page') != page_no:
                return False
            if anchor.get('primary_census_sha256') != sha(primary_bytes):
                return False
            owners = [row for row in organizers if row.get('section') == anchor.get('section')
                      and row.get('pages') == [unit.get('page_start'), unit.get('page_end')]]
            if anchor.get('unit_kind') == 'printed_code_column':
                if (len(owners) != 1 or owners[0].get('column_captions', {}).get(str(anchor.get('column')))
                        != anchor.get('column_caption')):
                    return False
            caption = anchor.get('column_caption')
            if isinstance(caption, str) and caption.strip() and compact(caption).casefold() not in text.casefold():
                # Column captions may continue across a page break; verify on
                # any physical page in this same independently censused table.
                start, end = unit.get('page_start'), unit.get('page_end')
                if not all(compact(caption).casefold() not in compact(pdf[p - 1].get_text('text')).casefold()
                           for p in range(start, end + 1)):
                    return False
            if anchor.get('source_label_count') != unit.get('expected_learning_count'):
                return False
            if anchor.get('unit_kind') == 'printed_code_column':
                section, column = anchor.get('section'), anchor.get('column')
                bound = item_code_labels.get((section, column), [])
                family = anchor.get('family')
                if family:
                    bound = [(item_id, row) for item_id, row in bound
                             if row.get('code', '').startswith(family)]
                expected = unit.get('item_ids', [])
                return (len(bound) == len(expected) == unit.get('expected_learning_count')
                        and {item_id for item_id, _ in bound} == set(expected))
            if anchor.get('unit_kind') == 'uncoded_learning_list':
                return (anchor.get('source_receipt_sha256') == sha(receipt_bytes)
                        and unit.get('expected_learning_count') == anchor.get('source_learning_count'))
            return False

        groups = collections.defaultdict(list)
        source_group_meta = {}
        for key, rows in item_code_labels.items():
            section, column = key
            meta = next(org for org in organizers if org['section'] == section
                        and any(row[1]['page'] in range(org['pages'][0], org['pages'][1] + 1) for row in rows))
            for item_id, label in rows:
                item = current[item_id]
                item_scopes = {scope[2] for scope in _item_scopes(item) if scope[:2] == ('SP', 'EM')}
                if len(item_scopes) != 1:
                    raise SystemExit(f'code item scope is ambiguous in current source: {item_id}')
                component = next(iter(item_scopes))
                groups[(section, column, component)].append((item_id, label))
                source_group_meta[(section, column, component)] = meta

        census_by_scope = {}
        samples = []
        core_assignment = collections.defaultdict(set)
        deferred_assignment = collections.defaultdict(set)

        def append_unit(component, rows, *, deferred, label, stratum, excerpt,
                        page_start, page_end, evidence_page, anchor, reason=None):
            ids = sorted({item_id for item_id, _ in rows})
            if not ids:
                return None
            unit = {'label': label, 'page_start': page_start, 'page_end': page_end,
                    'stratum': stratum, 'expected_learning_count': len(ids), 'item_ids': ids,
                    'evidence_page': evidence_page, 'excerpt': excerpt,
                    'primary_position_anchor': anchor}
            if deferred:
                unit.update({'disposition': 'later_batch', 'reason': reason,
                             'policy_reference': POLICY_PATH})
                deferred_assignment[component].update(ids)
            else:
                core_assignment[component].update(ids)
            return unit

        # Core code units and explicitly deferred organizer columns.
        for (section, column, component), rows in sorted(groups.items(), key=lambda row: str(row[0])):
            meta = source_group_meta[(section, column, component)]
            is_fgb = meta.get('table') == 'fgb'
            is_lgg_lpp_mixed = section == 'Organizador curricular da área de Linguagens e suas Tecnologias'
            family = None
            target_component = component
            if is_lgg_lpp_mixed:
                codes = {row.get('code', '')[:5] for _, row in rows}
                if codes == {'EM13L'}:
                    # Split this mixed source unit using its printed code labels
                    # and the explicit LP scope description on pp.68/72.
                    family = 'EM13LP' if component == 'Língua Portuguesa' else 'EM13LGG'
                elif component == 'Língua Portuguesa':
                    family = 'EM13LP'
                else:
                    family = 'EM13LGG'
                rows = [(item_id, row) for item_id, row in rows if row.get('code', '').startswith(family)]
            if is_fgb:
                expected = FGB_COUNTS.get(target_component)
                if expected is None or len(rows) != expected:
                    raise SystemExit(f'FGB primary column count mismatch for {section}/{target_component}: {len(rows)}')
            start, end = meta['pages']
            heading_page = start
            caption = meta.get('column_captions', {}).get(str(column))
            anchor = {'source_id': SOURCE_ID, 'page': heading_page,
                      'primary_census_sha256': sha(primary_bytes),
                      'source_label_count': len(rows), 'unit_kind': 'printed_code_column',
                      'section': section, 'column': column, 'column_caption': caption,
                      'family': family, 'table': meta.get('table')}
            is_core = is_fgb
            excerpt = section
            reason = ('FGB organizer is part of the first progressive core.' if is_core else
                      ('Itinerário formativo: later batch under the delivery policy; preserve the complete printed occurrence and its component context.'
                       if 'itinerário' in section.casefold() or 'integrado' in section.casefold()
                       else 'Additional training organizer: later batch under the delivery policy; preserve the complete printed occurrence.'))
            unit = append_unit(target_component, rows, deferred=not is_core,
                               label=f"{'FGB' if is_core else 'Deferred'} — {section} — column {column} — {target_component}",
                               stratum=f"{section} / column {column} / {target_component}",
                               excerpt=caption or excerpt, page_start=start, page_end=end,
                               evidence_page=heading_page, anchor=anchor, reason=reason)
            if unit and is_core:
                candidates = sorted((current[item_id] for item_id in unit['item_ids']),
                                    key=lambda item: (sha(item['id'].encode()), item['id']))
                chosen = next((item for item in candidates
                               if exact_sample_fragments(item) and literal_reviewer(item, bsource)), None)
                if chosen is None:
                    raise SystemExit(f'no exact primary sample in FGB unit {unit["label"]}')
                page = next(e['page'] for e in chosen.get('evidence', [])
                            if e.get('source_id') == SOURCE_ID and type(e.get('page')) is int
                            and e.get('evidence_role') != 'code_locator')
                samples.append({'actor_id': 'curriculos-abertos:deterministic-page-check',
                                'actor_type': 'automated', 'artifact_sha256': SOURCE_SHA,
                                'code': chosen.get('code'), 'component': target_component,
                                'extraction_flags': [], 'item_id': chosen['id'],
                                'literal_text_in_page': True, 'method': 'stratified-hash-first-last-v1',
                                'scope': 'Source-led FGB sample selected from exact component and printed code column.',
                                'source_id': SOURCE_ID, 'stage': 'EM', 'uf': 'SP', 'page': page,
                                'text_sha256': sha(chosen['text'].encode()),
                                'year_stratum': unit['stratum']})

        # Numbered competencies are independently counted as source occurrences;
        # the two CNT lists intentionally remain separate and both are retained.
        for source_unit in uncoded.get('units', []):
            unit_id = source_unit.get('unit_id')
            ids = [item_id for item_id in source_unit.get('ids', []) if item_id in current]
            if unit_id == 'sp-curriculo-em-isbn:list:general-competencies':
                component = None
                is_core = True
            else:
                component = COMPETENCY_UNITS.get(unit_id)
                is_core = component is not None
            if component is None and unit_id != 'sp-curriculo-em-isbn:list:general-competencies':
                continue
            if len(ids) != source_unit.get('uncoded_learning_count'):
                raise SystemExit(f'uncoded source occurrence count mismatch: {unit_id}')
            evidence = source_unit['source_evidence'][0]
            pages = sorted({e.get('page') for item_id in ids for e in current[item_id].get('evidence', [])
                            if e.get('source_id') == SOURCE_ID and type(e.get('page')) is int})
            start, end = (min(pages), max(pages)) if pages else (evidence['page'], evidence['page'])
            anchor = {'source_id': SOURCE_ID, 'page': evidence['page'],
                      'primary_census_sha256': sha(primary_bytes),
                      'source_receipt_sha256': sha(receipt_bytes),
                      'source_label_count': len(ids), 'source_learning_count': len(ids),
                      'unit_kind': 'uncoded_learning_list', 'unit_id': unit_id}
            unit = append_unit(component, [(item_id, {}) for item_id in ids], deferred=not is_core,
                               label=f"{'Core' if is_core else 'Deferred'} — {unit_id}",
                               stratum=unit_id, excerpt=evidence.get('excerpt'),
                               page_start=start, page_end=end, evidence_page=evidence['page'],
                               anchor=anchor,
                               reason=None if is_core else 'Cross-cutting or supplementary organizer occurrence; preserve and evaluate in a later batch under the delivery policy.')
            if is_core:
                candidates = sorted((current[item_id] for item_id in ids),
                                    key=lambda item: (sha(item['id'].encode()), item['id']))
                chosen = next((item for item in candidates
                               if exact_sample_fragments(item) and literal_reviewer(item, bsource)), None)
                if chosen is None:
                    raise SystemExit(f'no exact primary sample in uncoded unit {unit_id}')
                page = next(e['page'] for e in chosen.get('evidence', [])
                            if e.get('source_id') == SOURCE_ID and type(e.get('page')) is int
                            and e.get('excerpt', '').strip())
                samples.append({'actor_id': 'curriculos-abertos:deterministic-page-check',
                                'actor_type': 'automated', 'artifact_sha256': SOURCE_SHA,
                                'code': None, 'component': component,
                                'extraction_flags': [], 'item_id': chosen['id'],
                                'literal_text_in_page': True, 'method': 'stratified-hash-first-last-v1',
                                'scope': 'Source-led EM competence-list sample selected from exact documentary unit.',
                                'source_id': SOURCE_ID, 'stage': 'EM', 'uf': 'SP', 'page': page,
                                'text_sha256': sha(chosen['text'].encode()),
                                'year_stratum': unit['stratum']})

        # The source inventory declares five EM components and a non-component
        # organizer for the general competencies plus later-batch cross-cutting
        # and technical itineraries. These records remain in the publication.
        stage_none_ids = by_scope[None]
        censi = []
        for component in [*COMPONENTS, None]:
            core_ids, deferred_ids = core_assignment[component], deferred_assignment[component]
            expected = by_scope[component]
            if core_ids & deferred_ids or core_ids | deferred_ids != expected:
                raise SystemExit(f'core/deferred source census does not partition {component!r}: '
                                 f'core={len(core_ids)}, deferred={len(deferred_ids)}, source={len(expected)}')
            all_units = []
            # Collect units from printed column and competency sections for this scope.
            for key, rows in sorted(groups.items(), key=lambda row: str(row[0])):
                section, column, assigned_component = key
                if assigned_component != component:
                    continue
                meta = source_group_meta[key]
                source_ids = {item_id for item_id, _ in rows}
                if meta.get('table') == 'fgb':
                    is_mixed = section == 'Organizador curricular da área de Linguagens e suas Tecnologias'
                    if is_mixed:
                        family = 'EM13LP' if component == 'Língua Portuguesa' else 'EM13LGG'
                        source_ids = {item_id for item_id in source_ids
                                      if current[item_id].get('code', '').startswith(family)}
                    chosen_ids = sorted(source_ids)
                    if not chosen_ids:
                        continue
                    start, end = meta['pages']; caption = meta.get('column_captions', {}).get(str(column))
                    family = ('EM13LP' if component == 'Língua Portuguesa' else 'EM13LGG') if is_mixed else None
                    anchor = {'source_id': SOURCE_ID, 'page': start,
                              'primary_census_sha256': sha(primary_bytes),
                              'source_label_count': len(chosen_ids), 'unit_kind': 'printed_code_column',
                              'section': section, 'column': column, 'column_caption': caption,
                              'family': family, 'table': meta.get('table')}
                    unit = {'label': f"FGB — {section} — col {column} — {component}",
                            'page_start': start, 'page_end': end,
                            'stratum': f"FGB/{section}/column-{column}/{component}",
                            'expected_learning_count': len(chosen_ids), 'item_ids': chosen_ids,
                            'evidence_page': start, 'excerpt': caption or section,
                            'primary_position_anchor': anchor}
                    all_units.append(unit)
            for source_unit in uncoded.get('units', []):
                unit_id = source_unit.get('unit_id')
                if ((component is None and unit_id != 'sp-curriculo-em-isbn:list:general-competencies')
                        or (component is not None and COMPETENCY_UNITS.get(unit_id) != component)):
                    continue
                ids = [item_id for item_id in source_unit.get('ids', []) if item_id in expected]
                if not ids:
                    continue
                evidence = source_unit['source_evidence'][0]
                pages = sorted({e.get('page') for item_id in ids for e in current[item_id].get('evidence', [])
                                if e.get('source_id') == SOURCE_ID and type(e.get('page')) is int})
                start, end = min(pages), max(pages)
                all_units.append({'label': f"Core — {unit_id}", 'page_start': start, 'page_end': end,
                                  'stratum': unit_id, 'expected_learning_count': len(ids), 'item_ids': ids,
                                  'evidence_page': evidence['page'], 'excerpt': evidence['excerpt'],
                                  'primary_position_anchor': {'source_id': SOURCE_ID,
                                      'page': evidence['page'], 'primary_census_sha256': sha(primary_bytes),
                                      'source_receipt_sha256': sha(receipt_bytes),
                                      'source_label_count': len(ids), 'source_learning_count': len(ids),
                                      'unit_kind': 'uncoded_learning_list', 'unit_id': unit_id}})
            deferred_units = []
            # Each source organizer/printed column is a separate deferred risk unit.
            if component is not None:
                for key, rows in sorted(groups.items(), key=lambda row: str(row[0])):
                    section, column, assigned_component = key
                    if assigned_component != component:
                        continue
                    meta = source_group_meta[key]
                    if meta.get('table') == 'fgb':
                        continue
                    ids = sorted({item_id for item_id, _ in rows})
                    start, end = meta['pages']; caption = meta.get('column_captions', {}).get(str(column))
                    reason = ('Itinerários e organizadores adicionais avançam em lote posterior; este recorte '
                              'preserva a ocorrência e o contexto da coluna, sem apresentá-la como núcleo processado.')
                    deferred_units.append({'label': f"Deferred — {section} — column {column} — {component}",
                        'page_start': start, 'page_end': end,
                        'stratum': f"Deferred/{section}/column-{column}/{component}",
                        'expected_learning_count': len(ids), 'item_ids': ids,
                        'evidence_page': start, 'excerpt': caption or section,
                        'primary_position_anchor': {'source_id': SOURCE_ID, 'page': start,
                            'primary_census_sha256': sha(primary_bytes), 'source_label_count': len(ids),
                            'unit_kind': 'printed_code_column', 'section': section, 'column': column,
                            'column_caption': caption, 'family': None, 'table': meta.get('table')},
                        'disposition': 'later_batch', 'reason': reason,
                        'policy_reference': POLICY_PATH})
            else:
                # General competencies are the FGB core; itinerary-axis and
                # technical pathway columns remain explicitly deferred.
                for (section, column), rows in sorted(item_code_labels.items(), key=lambda row: str(row[0])):
                    meta = next(org for org in organizers if org['section'] == section
                                and org['pages'][0] <= rows[0][1]['page'] <= org['pages'][1])
                    ids = sorted(item_id for item_id, _ in rows
                                 if item_id in stage_none_ids and meta.get('table') != 'fgb')
                    if not ids:
                        continue
                    start, end = meta['pages']; caption = meta.get('column_captions', {}).get(str(column))
                    deferred_units.append({'label': f"Deferred — {section} — column {column} — cross-cutting",
                        'page_start': start, 'page_end': end,
                        'stratum': f"Deferred/{section}/column-{column}/noncomponent",
                        'expected_learning_count': len(ids), 'item_ids': ids,
                        'evidence_page': start, 'excerpt': caption or section,
                        'primary_position_anchor': {'source_id': SOURCE_ID, 'page': start,
                            'primary_census_sha256': sha(primary_bytes), 'source_label_count': len(ids),
                            'unit_kind': 'printed_code_column', 'section': section, 'column': column,
                            'column_caption': caption, 'family': None, 'table': meta.get('table')},
                        'disposition': 'later_batch',
                        'reason': 'Cross-cutting or technical itinerary organizer; preserve the full source occurrence for a later batch.',
                        'policy_reference': POLICY_PATH})
            for unit in deferred_units:
                ids = unit['item_ids']
                deferred_assignment[component].update(ids)
                all_units.append(unit)
            assigned_core = set(item_id for unit in all_units if unit.get('disposition') != 'later_batch'
                                for item_id in unit.get('item_ids', []))
            assigned_deferred = set(item_id for unit in all_units if unit.get('disposition') == 'later_batch'
                                    for item_id in unit.get('item_ids', []))
            if assigned_core & assigned_deferred or assigned_core | assigned_deferred != expected:
                raise SystemExit(f'final censi units do not exactly partition scope {component!r}')
            censi.append({'stage': 'EM', 'component': component, 'artifact_sha256': SOURCE_SHA,
                          **({'noncomponent_scope_label': 'Competências gerais e organizações transversais do Ensino Médio'}
                             if component is None else {}),
                          'method': 'independent-primary-code-column-plus-whole-source-receipt-census-v1',
                          'reviewer': 'agent:sp-em-primary-census-and-document-policy-review-20261105',
                          'independent_of_extraction': True,
                          'units': [u for u in all_units if u.get('disposition') != 'later_batch'],
                          'deferred_units': [u for u in all_units if u.get('disposition') == 'later_batch']})

        if len(samples) != 11:
            raise SystemExit(f'expected one sample for each of 11 core EM source units, found {len(samples)}')
        for target in (bsource, isource):
            target['progressive_census'] = copy.deepcopy(censi)

        # Retain legacy samples by default. Supersede only stale EM samples for
        # the exact core sample IDs being rebound; deferred samples are routed
        # to their explicit later-batch units by the gate.
        base_samples = copy.deepcopy(bundle.get('verification', {}).get('samples', []))
        new_sample_ids = {sample['item_id'] for sample in samples}
        superseded = [sample for sample in base_samples if isinstance(sample, dict)
                      and sample.get('source_id') == SOURCE_ID and sample.get('stage') == 'EM'
                      and sample.get('item_id') in new_sample_ids]
        bundle.setdefault('verification', {})['samples'] = [sample for sample in base_samples
            if not (isinstance(sample, dict) and sample.get('source_id') == SOURCE_ID
                    and sample.get('stage') == 'EM' and sample.get('item_id') in new_sample_ids)]
        bundle['verification']['samples'].extend(copy.deepcopy(samples))

        result = inspect_progressive(
            bundle, inventory, required_ufs=('SP',), literal_reviewer=literal_reviewer,
            census_evidence_reviewer=evidence_reviewer,
            typographic_sample_reviewer=make_typographic_reviewer(ROOT),
            literal_attestation_reviewer=lambda item, source, sample:
                verify_literal_attestation(ROOT, item, source, sample),
            position_reviewer=make_position_reviewer(ROOT),
            ocr_evidence_reviewer=lambda item, source, evidence: verify_derived_ocr(ROOT, item, source, evidence))
        target_rows = [row for row in result['scope_readiness'] if row.get('uf') == 'SP'
                       and row.get('stage') == 'EM'
                       and (row.get('component') in COMPONENTS or row.get('component') is None)]
        if len(target_rows) != 6:
            raise SystemExit(f'expected five component scopes plus one non-component scope, found {len(target_rows)}')
        if len(core_assignment[None]) != 10:
            raise SystemExit('non-component EM core must retain the ten general competencies')
        report = {
            'schema': 'sp-em-progressive-core-census-delta/1',
            'status': 'proposed_uninstalled', 'base': BASE_ID, 'manifest_sha256': BASE_SHA,
            'source_id': SOURCE_ID, 'source_sha256': SOURCE_SHA,
            'primary_census_sha256': sha(primary_bytes), 'whole_source_receipt_sha256': sha(receipt_bytes),
            'whole_source_verification_sha256': sha(RECEIPT_VERIFY.read_bytes()),
            'independent_verification_sha256': sha(INDEPENDENT.read_bytes()),
            'source_scope_map_sha256': sha(SCOPE_MAP.read_bytes()),
            'uncoded_reconciliation_sha256': sha(UNCODED.read_bytes()),
            'core_learning_count': sum(len(core_assignment[c]) for c in [*COMPONENTS, None]),
            'core_counts_by_scope': {str(c): len(core_assignment[c]) for c in [*COMPONENTS, None]},
            'deferred_counts_by_scope': {str(c): len(deferred_assignment[c]) for c in [*COMPONENTS, None]},
            'sample_additions': samples,
            'superseded_legacy_samples': [{'item_id': s.get('item_id'),
                'sample_preimage_sha256': sha(canonical(s))} for s in superseded],
            'progressive_census': censi,
            'focused_in_memory_gate': {'progressive_ready_scopes': result['progressive_ready_scopes'],
                'required_scopes': result['required_scopes'], 'target_em_scopes': target_rows,
                'errors_relevant_to_sp': [e for e in result['errors'] if e.get('uf') == 'SP' or
                    any(i.get('id') == e.get('item_id') and i.get('uf') == 'SP' for i in bundle['items'])],
                'pending_relevant_to_sp': [p for p in result['pending'] if p.get('uf') == 'SP' or
                    p.get('source_id') == SOURCE_ID]},
            'noncomponent_scope_label': 'Competências gerais e organizações transversais do Ensino Médio',
            'preconditions': ['The proposal is bound only to the current immutable common base and source hashes.',
                'All source records and legacy evidence stay preserved in the candidate; only the progressive census and sample list change.',
                'Itineraries and technical formations are explicitly deferred with complete source IDs, section anchors, and policy reasons.',
                'The ten FGB general competencies remain a separate non-component core organizer, preserving the existing five component scopes.'],
            'limits': ['This is an in-memory focused gate, not a candidate, publication, or national release check.',
                'Independent review is identified in the censi; no human pedagogical approval is asserted.',
                'Readiness in this report does not change integral `ready`, SourceWhole, latest/default, or national acceptance.']}
        proposal_bytes = json.dumps(report, ensure_ascii=False, indent=2).encode() + b'\n'
        proposal_path.write_bytes(proposal_bytes)
        report_bytes = json.dumps(report['focused_in_memory_gate'], ensure_ascii=False, indent=2).encode() + b'\n'
        report_path.write_bytes(report_bytes)
        print(json.dumps({'status': 'proposed_uninstalled',
            'core_learning_count': report['core_learning_count'],
            'core_counts_by_scope': report['core_counts_by_scope'],
            'deferred_counts_by_scope': report['deferred_counts_by_scope'],
            'em_scopes_ready': sum(1 for row in target_rows if row.get('progressive_ready')),
            'em_scopes_total': len(target_rows), 'sample_count': len(samples),
            'sample_supersessions': len(superseded),
            'proposal': str(proposal_path.relative_to(ROOT)),
            'gate_report': str(report_path.relative_to(ROOT)), 'base_mutated': False}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
