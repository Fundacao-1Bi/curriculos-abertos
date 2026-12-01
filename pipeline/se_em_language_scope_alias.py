"""Fail-closed SE EM alias for LP organizers inside Linguagens FGB.

The reviewed source documents 54 EM13LP rows under the Linguagens area. This
callback changes evaluator scope assignment only; source positions and sample
labels remain untouched. It is enabled only for the exact source, report,
review, and item preimages pinned below.
"""
from __future__ import annotations

import hashlib
import json
import re
import gzip
from pathlib import Path

BASE_PUBLICATION = 'ca-b9550082c1d748039110'
BASE_MANIFEST_SHA = '9b59ceb5a26733cd1dadaed8cfc874ea49a873a5e3d3f4120aee96773825dc5f'
BASE_CONTENT_SHA = 'b9550082c1d74803911028597624616356c70913868324cc2d7aa53dc9717b68'
SOURCE = 'se-curriculo-em'
SOURCE_UF = 'SE'
PDF_SHA = '91fb4796d01e14370b67d0ca11b7069438a4127ff9c13c068ed2a6f65c3cb69b'
AREA = 'Linguagens e suas Tecnologias'
LOCAL_COMPONENT = 'Língua Portuguesa'
DECLARED_AREAS = (
    AREA,
    'Matemática e suas Tecnologias',
    'Ciências da Natureza e suas Tecnologias',
    'Ciências Humanas e Sociais Aplicadas',
)
SOURCE_CENSUS_SHA = '760605377d57c5a7eed07e3ec06a4eaa2e35d57b6b0ba113bcf862aa15a41592'
SCOPE_REVIEW_SHA = 'fb14fadb4afd7a211c1006d60a1c2db6db2ebc233c96bbd4e9c11bf4a6f2e2a3'
EXPECTED_TOTAL = 107
EXPECTED_LGG = 53
EXPECTED_LP = 54

# A changed-content successor has a separate, immutable proof package. These
# pins intentionally do not change the historical ca-b955 contract above.
SUCCESSOR_PUBLICATION = 'ca-a0ac3be6a0258bd2deeb'
SUCCESSOR_MANIFEST_SHA = '869611aaffc18411092e51b6b9be9145477deb1e438073783c6c4b90d712467e'
SUCCESSOR_CONTENT_SHA = 'a0ac3be6a0258bd2deeb778788c9f04b3e3620de98064e9ef4bd25e0b318bbf0'
SUCCESSOR_PARENT_PUBLICATION = BASE_PUBLICATION
SUCCESSOR_PARENT_CONTENT_SHA = BASE_CONTENT_SHA
PORTABILITY_SHA = 'a9070e9b83d7969b7c63d53c77f8d85f97ee952c29a316ece9b7abe6e5a20250'
PORTABILITY_AUDIT_SHA = 'df436ca9f3069ad6185e0df99bf2b8da2bb97f3c6f6cd1796f1c2321c54fde1a'
SHARED_SE_SHARD = 'data/bundles/em-long-run-se-successor-20261116-r2/items-rewrite-c8390d3fcd5d0b2f.jsonl.gz'
SHARED_SE_SHARD_SHA = '3fdc62afe5ad61f7a96c78a8fd17b86059db57b08ba0d3a70efea407cd6857a7'
SOURCE_CENSUS_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-lgg-source-census-p22-89-luna-v1.json'
SCOPE_REVIEW_PATH = 'var/jobs/em-national-20261116-r1/reviews/se-lgg-lp-scope-peer-luna-v1.json'
PORTABILITY_PATH = 'var/jobs/em-se-alias-ca-a0ac-portability-20261118-r1/portability-v1.json'
PORTABILITY_AUDIT_PATH = 'var/jobs/em-se-alias-ca-a0ac-portability-audit-20261118-r1/report.json'
SUCCESSOR_AREAS = list(DECLARED_AREAS)
LGG301_PUNCTUATION_EXCEPTION = {
    'item_id': 'ca:se-curriculo-em:5391f392cb659a56198e',
    'occurrence_key': 'SE-EM-p80-EM13LGG301-order04',
    'printed': 'EM13LGG301:',
    'normalized': 'EM13LGG301',
    'candidate': 'EM13LGG301',
    'page': 80,
    'locator': 'table:0/row:2/cell:1',
}

# ca-0577 is a child of the reviewed ca-a0ac manifest with one separately
# reviewed GO position delta.  Keep the route exact: the alias remains
# restricted to SE EM13LP records, while the child identity and its unrelated
# GO change are both checked before any assignment can be returned.
CA0577_PUBLICATION = 'ca-05775771f45d98015cfe'
CA0577_MANIFEST_PATH = 'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/snapshot.manifest.json'
CA0577_MANIFEST_SHA = '9b03d19977f17d51cfa1961e71d85ba463c681f87a60ef8ed3fdc27b2f9769da'
CA0577_CONTENT_SHA = '05775771f45d98015cfef9baea6ac1829c8d2d9ca9fe7c0941afd8d6bd7ae547'
CA0577_ITEMS_SHA = 'f458d1de3027186ebba83750eb4c920bbf58e582f305127a83f3dcd9cc367a31'
CA0577_PLAN_PATH = 'var/jobs/em-go-p494-compose-real-20261118-r2/staging/composition-plan.json'
CA0577_PLAN_SHA = 'f11d1ae24f79e9aa8eaf3b984f66ff40d1ef00a0026422ca91be4bb4708c534c'
CA0577_REPORT_PATH = 'var/jobs/em-go-p494-compose-real-20261118-r2/composition-report.json'
CA0577_REPORT_SHA = 'd5c37245d1c66d80cb6b258dfdd38756d32f81c8d60c583dce9bc453bde985e4'
CA0577_PRESERVATION_PATH = 'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/preservation-report.json'
CA0577_PRESERVATION_SHA = '6337ed2ca3432745d5c73ec357550e39875625cf313de10e0a6403fd14e4cfc8'
CA0577_GO_TARGET_ID = 'ca:go-dcgoem-portal-atual:3d255b2b0f06af2ff6bb'
CA0577_GO_BEFORE_SHA = 'd8afcb65536213a4658886734589e152dc4f946cddecee796f996d78d88f4ff5'
CA0577_GO_AFTER_SHA = '41bc66051aaeaaa0ab8df14b3f2ae7baa6478ab127987c06de3169e4ea5491c1'
CA0577_SE_SUCCESSOR_SHARD_SHA = SHARED_SE_SHARD_SHA
CA0577_GO_BASE_SHARD_PATH = 'data/bundles/ace01-sp-ca632-qa-sp-acceptance-1c67abfd-f7d1-4335-b4f4-527983b0cb65/items-00026.jsonl.gz'
CA0577_GO_BASE_SHARD_SHA = '42b785b39c5dacb02c08d7819f7550a0f7263160ddbed9c4d45b4cab6b9c2a86'
CA0577_GO_BASE_SOURCE_JSONL_SHA = 'e539e68b3b31ee73bd879befc2830940371f973fec43e357d27c36571f3598db'
CA0577_GO_PDF_SHA = '2b350b8a53e5072ba915489c749f55b91284f4d23531a08faf5ea7fed89ae1a9'


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _item_digest(item):
    payload = json.dumps(item, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':')).encode('utf-8')
    return _digest(payload)


def _canonical_digest(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    return _digest(payload)


def _proof_input_map(audit):
    inputs = audit.get('verified_inputs') if isinstance(audit, dict) else None
    if not isinstance(inputs, list):
        raise ValueError('successor portability audit inputs missing')
    return {row.get('path'): row.get('sha256') for row in inputs if isinstance(row, dict)}


def _validate_successor_rows(manifest, census_review, scope_review, portability, audit):
    """Validate the independently pinned 107-record preimage without filesystem I/O."""
    if (not isinstance(manifest, dict)
            or manifest.get('id') != SUCCESSOR_PUBLICATION
            or manifest.get('content_identity', {}).get('sha256') != SUCCESSOR_CONTENT_SHA
            or manifest.get('parent_publication') != SUCCESSOR_PARENT_PUBLICATION
            or manifest.get('parent_content_identity', {}).get('sha256') != SUCCESSOR_PARENT_CONTENT_SHA):
        raise ValueError('unreviewed ca-a0ac candidate identity')
    if (not isinstance(census_review, dict)
            or census_review.get('schema') != 'curriculos/em-source-first-visual-census/1'
            or census_review.get('status') != 'detached_read_only_evidence_no_acceptance'):
        raise ValueError('invalid source-first census proof')
    if (not isinstance(scope_review, dict)
            or scope_review.get('review_status') != 'scope_classification_peer_complete_detached_no_acceptance'
            or scope_review.get('count_reconciliation', {}).get('acceptance_granted') is not False
            or scope_review.get('count_reconciliation', {}).get('four_declared_components_preserved') is not True):
        raise ValueError('invalid detached scope peer review')
    if (not isinstance(portability, dict)
            or portability.get('schema') != 'curriculos/se-em-language-alias-portability-ca-a0ac/1'
            or portability.get('status') != '107_rows_compared_individually_detached_alias_runtime_not_portable_to_current_manifest'):
        raise ValueError('invalid ca-a0ac portability proof')
    if (not isinstance(audit, dict)
            or audit.get('schema') != 'curriculos/se-em-alias-ca-a0ac-independent-portability-audit/1'):
        raise ValueError('invalid independent successor portability audit')

    source_review = portability.get('source_review', {})
    census_counts = source_review.get('source_first_counts', {})
    base_review = portability.get('alias_reviewed_preimage', {})
    successor = portability.get('successor', {})
    summary = portability.get('summary', {})
    audit_inputs = _proof_input_map(audit)
    if (source_review.get('sha256') != SOURCE_CENSUS_SHA
            or source_review.get('source_pdf_sha256') != PDF_SHA
            or source_review.get('manifest_used_by_review') != BASE_MANIFEST_SHA
            or base_review.get('path') != 'var/jobs/em-national-20261116-r1/reviews/se-em-language-scope-alias-implementation-v1.json'
            or base_review.get('sha256') != '8610b268fa2b9e1f1f0739f9ed3f242cd7eac795819958e84cf0f9fa59f46d79'
            or base_review.get('base_publication') != BASE_PUBLICATION
            or base_review.get('base_manifest_sha256') != BASE_MANIFEST_SHA
            or base_review.get('base_content_identity_sha256') != BASE_CONTENT_SHA
            or base_review.get('expected_counts') != {'EM13LGG': EXPECTED_LGG, 'EM13LP': EXPECTED_LP, 'total': EXPECTED_TOTAL}
            or census_counts.get('complete_visual_FGB_learning_occurrences') != EXPECTED_TOTAL
            or census_counts.get('EM13LGG_occurrences') != EXPECTED_LGG
            or census_counts.get('EM13LP_occurrences') != EXPECTED_LP
            or census_counts.get('source_only') != 0
            or census_counts.get('candidate_only') != 0
            or census_counts.get('ambiguous') != 0):
        raise ValueError('source-first census or historical review pins mismatch')
    if (successor.get('publication') != SUCCESSOR_PUBLICATION
            or successor.get('manifest_sha256') != SUCCESSOR_MANIFEST_SHA
            or successor.get('content_identity_sha256') != SUCCESSOR_CONTENT_SHA
            or successor.get('parent_publication') != SUCCESSOR_PARENT_PUBLICATION
            or successor.get('parent_content_identity_sha256') != SUCCESSOR_PARENT_CONTENT_SHA
            or successor.get('shared_se_item_shard_path') != SHARED_SE_SHARD
            or successor.get('shared_se_item_shard_sha256') != SHARED_SE_SHARD_SHA
            or successor.get('base_and_successor_shard_hash_equal') is not True):
        raise ValueError('successor or shared-shard portability pins mismatch')
    manifest_parts = [part for part in manifest.get('parts', [])
                      if isinstance(part, dict) and part.get('path') == SHARED_SE_SHARD]
    if (len(manifest_parts) != 1 or manifest_parts[0].get('kind') != 'items'
            or manifest_parts[0].get('sha256') != SHARED_SE_SHARD_SHA):
        raise ValueError('successor manifest does not pin the reviewed shared SE shard')

    counts = summary.get('families', {})
    audit_shard = audit.get('shard_reproduction', {})
    audit_codes = audit.get('code_literal_exception', {})
    audit_source = audit.get('source_reviews_and_scope', {})
    audit_successor = audit.get('alias_portability_assessment', {})
    if (summary.get('records_compared') != EXPECTED_TOTAL
            or counts != {'EM13LGG': EXPECTED_LGG, 'EM13LP': EXPECTED_LP}
            or summary.get('unique_ids') != EXPECTED_TOTAL
            or summary.get('passed_rows') != EXPECTED_TOTAL
            or summary.get('mismatch_rows') != 0
            or summary.get('checks_passed', {}).get('code_equal_normalized') != EXPECTED_TOTAL
            or summary.get('checks_passed', {}).get('code_literal_exact') != EXPECTED_TOTAL - 1
            or summary.get('checks_passed', {}).get('text_exact_census_hash') != EXPECTED_TOTAL
            or summary.get('checks_passed', {}).get('text_value_equal') != EXPECTED_TOTAL
            or summary.get('checks_passed', {}).get('object_hash_equal') != EXPECTED_TOTAL
            or summary.get('checks_passed', {}).get('position_stage_area_equal') != EXPECTED_TOTAL
            or summary.get('checks_passed', {}).get('lp_local_component_preserved') != EXPECTED_TOTAL
            or summary.get('checks_passed', {}).get('evidence_page_locator_exact') != EXPECTED_TOTAL
            or audit_shard.get('sha256') != SHARED_SE_SHARD_SHA
            or audit_shard.get('proof_ids_present_in_successor_shard') != EXPECTED_TOTAL
            or audit_shard.get('proof_ids_missing') != []
            or audit_shard.get('record_family_counts') != counts
            or audit_shard.get('checks', {}).get('canonical_item_sha_equal') != EXPECTED_TOTAL
            or audit_shard.get('checks', {}).get('page_locator_equal') != EXPECTED_TOTAL
            or audit_codes.get('literal_exact_total') != EXPECTED_TOTAL - 1
            or audit_codes.get('normalized_code_equal_total') != EXPECTED_TOTAL
            or audit_codes.get('difference_count') != 1
            or audit_codes.get('difference') != [LGG301_PUNCTUATION_EXCEPTION]
            or audit_source.get('original_visual_census_sha256') != SOURCE_CENSUS_SHA
            or audit_source.get('peer_review_sha256') != SCOPE_REVIEW_SHA
            or audit_source.get('source_pdf_sha256_pinned') != PDF_SHA
            or audit_source.get('four_em_areas_preserved_in_successor') is not True
            or audit_source.get('linguagens_census_present') is not False
            or audit_successor.get('successor_publication') != SUCCESSOR_PUBLICATION
            or audit_successor.get('publication_matches_base') is not False
            or audit_successor.get('successor_content_identity_matches_base') is not False
            or audit_inputs.get(PORTABILITY_PATH) != PORTABILITY_SHA
            or audit_inputs.get(SOURCE_CENSUS_PATH) != SOURCE_CENSUS_SHA
            or audit_inputs.get(SCOPE_REVIEW_PATH) != SCOPE_REVIEW_SHA):
        raise ValueError('portability/audit summaries are incomplete or inconsistent')

    occurrences = census_review.get('occurrences')
    rows = portability.get('rows')
    if not isinstance(occurrences, list) or len(occurrences) != EXPECTED_TOTAL:
        raise ValueError('source-first occurrence list must contain exactly 107 rows')
    if not isinstance(rows, list) or len(rows) != EXPECTED_TOTAL:
        raise ValueError('portability proof must contain exactly 107 rows')
    occurrence_map = {}
    for occurrence in occurrences:
        if not isinstance(occurrence, dict):
            raise ValueError('invalid source-first occurrence')
        candidate = occurrence.get('current_candidate')
        source = occurrence.get('source')
        if (not isinstance(candidate, dict) or not isinstance(source, dict)
                or occurrence.get('disposition') != 'mapped_source_occurrence'):
            raise ValueError('unbound source-first occurrence')
        item_id = candidate.get('item_id')
        if not isinstance(item_id, str) or not item_id or item_id in occurrence_map:
            raise ValueError('duplicate or invalid source-first item ID')
        occurrence_map[item_id] = occurrence

    mappings = {}
    family_counts = {'EM13LGG': 0, 'EM13LP': 0}
    literal_exceptions = []
    for row in rows:
        if not isinstance(row, dict) or row.get('status') != 'pass':
            raise ValueError('invalid successor portability row')
        item_id = row.get('item_id')
        if not isinstance(item_id, str) or not item_id or item_id in mappings:
            raise ValueError('duplicate or invalid portability item ID')
        occurrence = occurrence_map.get(item_id)
        if occurrence is None:
            raise ValueError('portability proof contains an ID absent from source census')
        candidate = occurrence['current_candidate']
        source_anchor = occurrence['source']
        code = row.get('code', {})
        family = row.get('family')
        checks = row.get('checks', {})
        if family not in family_counts:
            raise ValueError('unexpected code family in portability proof')
        required_checks = ('id_equal', 'code_equal_normalized', 'text_exact_census_hash',
                           'text_value_equal', 'object_hash_equal', 'position_stage_area_equal',
                           'lp_local_component_preserved', 'evidence_page_locator_exact')
        if (any(checks.get(name) is not True for name in required_checks)
                or code.get('successor') != candidate.get('code')
                or code.get('normalized') != code.get('successor')
                or candidate.get('publication') != BASE_PUBLICATION
                or candidate.get('text_sha256') != row.get('text', {}).get('source_sha256')
                or row.get('text', {}).get('pinned_candidate_sha256') != candidate.get('text_sha256')
                or row.get('text', {}).get('source_sha256') != row.get('text', {}).get('successor_sha256')
                or row.get('text', {}).get('source_body') != row.get('text', {}).get('successor_text')
                or row.get('hashes', {}).get('pinned_candidate_object_sha256') != candidate.get('candidate_object_sha256')
                or row.get('hashes', {}).get('successor_object_sha256') != candidate.get('candidate_object_sha256')
                or type(source_anchor.get('physical_pdf_page')) is not int
                or row.get('page', {}).get('source_physical_pdf') != source_anchor.get('physical_pdf_page')
                or row.get('page', {}).get('successor_evidence_pages') != [source_anchor.get('physical_pdf_page')]
                or row.get('locator', {}).get('source') != source_anchor.get('table_row_cell_locator')
                or not any(isinstance(evidence, dict)
                           and evidence.get('locator') == source_anchor.get('table_row_cell_locator')
                           and evidence.get('page') == source_anchor.get('physical_pdf_page')
                           for evidence in row.get('locator', {}).get('successor_matching_evidence', []))):
            raise ValueError('portability row preimages do not match source-first occurrence')
        positions = row.get('successor_positions_as_stored')
        if (not isinstance(positions, list) or len(positions) != 1
                or _canonical_digest(positions) != row.get('hashes', {}).get('successor_positions_sha256')):
            raise ValueError('successor position preimage is invalid')
        position = positions[0]
        if (position.get('stage') != 'EM'
                or position.get('area') != AREA
                or (family == 'EM13LP' and position.get('component') != LOCAL_COMPONENT)
                or (family == 'EM13LGG' and position.get('component') is not None)):
            raise ValueError('successor position does not preserve reviewed LP/LGG structure')
        printed = code.get('printed')
        if printed != code.get('normalized'):
            literal_exceptions.append({
                'item_id': item_id,
                'occurrence_key': row.get('occurrence_key'),
                'printed': printed,
                'normalized': code.get('normalized'),
                'candidate': code.get('successor'),
                'page': source_anchor.get('physical_pdf_page'),
                'locator': source_anchor.get('table_row_cell_locator'),
            })
        family_counts[family] += 1
        mappings[item_id] = {
            'family': family,
            'code': code['successor'],
            'text_sha256': row['text']['successor_sha256'],
            'object_sha256': row['hashes']['successor_object_sha256'],
            'positions_sha256': row['hashes']['successor_positions_sha256'],
            'page': source_anchor['physical_pdf_page'],
            'locator': source_anchor['table_row_cell_locator'],
        }
    if set(mappings) != set(occurrence_map) or family_counts != {'EM13LGG': EXPECTED_LGG, 'EM13LP': EXPECTED_LP}:
        raise ValueError('successor source/candidate IDs or family counts differ')
    if literal_exceptions != [LGG301_PUNCTUATION_EXCEPTION]:
        raise ValueError('unreviewed printed-code punctuation difference')
    return mappings


def compile_successor_alias_reviewer(manifest_bytes, source_census_bytes, scope_review_bytes,
                                     portability_bytes, portability_audit_bytes):
    """Compile a ca-a0ac-only scope alias from exact detached evidence pins."""
    expected = (
        (source_census_bytes, SOURCE_CENSUS_SHA, 'source census'),
        (scope_review_bytes, SCOPE_REVIEW_SHA, 'scope peer review'),
        (portability_bytes, PORTABILITY_SHA, 'successor portability proof'),
        (portability_audit_bytes, PORTABILITY_AUDIT_SHA, 'independent portability audit'),
    )
    for payload, digest, label in expected:
        if not isinstance(payload, bytes) or _digest(payload) != digest:
            raise ValueError(f'unreviewed ca-a0ac {label}')
    if _digest(manifest_bytes) != SUCCESSOR_MANIFEST_SHA:
        raise ValueError('unreviewed ca-a0ac manifest bytes')
    manifest = json.loads(manifest_bytes)
    census_review = json.loads(source_census_bytes)
    scope_review = json.loads(scope_review_bytes)
    portability = json.loads(portability_bytes)
    audit = json.loads(portability_audit_bytes)
    mappings = _validate_successor_rows(manifest, census_review, scope_review, portability, audit)
    source_rows = [source for source in manifest.get('sources', [])
                   if isinstance(source, dict) and source.get('id') == SOURCE]
    if len(source_rows) != 1:
        raise ValueError('successor SE source identity missing or ambiguous')
    expected_source = source_rows[0]
    if (expected_source.get('uf') != SOURCE_UF
            or expected_source.get('sha256') != PDF_SHA
            or expected_source.get('stages') != ['EM']
            or expected_source.get('stage_component_inventory', {}).get('EM') != SUCCESSOR_AREAS):
        raise ValueError('successor SE source/area inventory differs from reviewed proof')
    expected_source_digest = _canonical_digest(expected_source)

    def reviewed_assignment(item, source):
        if (not isinstance(item, dict) or not isinstance(source, dict)
                or _canonical_digest(source) != expected_source_digest
                or source.get('id') != SOURCE or source.get('uf') != SOURCE_UF
                or source.get('sha256') != PDF_SHA
                or item.get('source_id') != SOURCE or item.get('uf') != SOURCE_UF):
            return None
        row = mappings.get(item.get('id'))
        if row is None or row['family'] != 'EM13LP':
            return None
        if (item.get('code') != row['code']
                or not isinstance(item.get('text'), str)
                or _digest(item['text'].encode('utf-8')) != row['text_sha256']
                or _item_digest(item) != row['object_sha256']
                or _canonical_digest(item.get('positions')) != row['positions_sha256']):
            return None
        positions = item.get('positions')
        if (not isinstance(positions, list) or len(positions) != 1
                or not isinstance(positions[0], dict)
                or positions[0].get('stage') != 'EM'
                or positions[0].get('area') != AREA
                or positions[0].get('component') != LOCAL_COMPONENT):
            return None
        evidence = item.get('evidence')
        if not isinstance(evidence, list) or not any(
                isinstance(entry, dict) and entry.get('source_id') == SOURCE
                and entry.get('page') == row['page'] and entry.get('locator') == row['locator']
                and isinstance(entry.get('excerpt'), str) and entry['excerpt'].strip()
                for entry in evidence):
            return None
        return ('EM', AREA)

    return reviewed_assignment


def _validate_ca0577_delta(manifest, plan, composition, preservation):
    """Accept only the exact ca-a0ac child and the pinned GO p494 delta proof."""
    if (manifest.get('id') != CA0577_PUBLICATION
            or manifest.get('content_identity', {}).get('sha256') != CA0577_CONTENT_SHA
            or manifest.get('content_identity', {}).get('items_jsonl_sha256') != CA0577_ITEMS_SHA
            or manifest.get('parent_publication') != SUCCESSOR_PUBLICATION
            or manifest.get('parent_content_identity', {}).get('sha256') != SUCCESSOR_CONTENT_SHA
            or manifest.get('parent_content_identity', {}).get('items_jsonl_sha256') != 'fe4063549934de88fcb208431d1f85403b7c8842fced5ced6cbffcd4ff2aa984'
            or manifest.get('parent_content_identity', {}).get('relations_jsonl_sha256') != '7744067d56591e1d70eb5b44a17a7af94c7c6ae61d5c98d5cfb20d16a8ca4fcd'):
        raise ValueError('unreviewed ca-0577 identity or parent')

    parts = manifest.get('parts', [])
    go_parts = [part for part in parts if isinstance(part, dict)
                and part.get('path') == 'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/items-rewrite-4e3bb255ea332b0a.jsonl.gz']
    se_parts = [part for part in parts if isinstance(part, dict) and part.get('path') == SHARED_SE_SHARD]
    if (len(go_parts) != 1 or go_parts[0].get('kind') != 'items'
            or go_parts[0].get('sha256') != '3d73d181de3d6876e743f905fbb932fd4a57c7e1819ce0b5bae0b515473a592f'
            or len(se_parts) != 1 or se_parts[0].get('kind') != 'items'
            or se_parts[0].get('sha256') != CA0577_SE_SUCCESSOR_SHARD_SHA):
        raise ValueError('ca-0577 item shard pins differ from reviewed successor')

    target = {
        'after_item_sha256': CA0577_GO_AFTER_SHA,
        'after_sample_sha256': '23f95e3b7bf41695ee9eca23566a87ecf189000c8ac2e338eeb823ee55170baa',
        'before_item_sha256': CA0577_GO_BEFORE_SHA,
        'before_sample_sha256': 'fd9ef9891b7c1f1f3c5210e4c34b44b5f1e1ad23842876f1de5c5c981fae9838',
        'code': 'GO-EMCH605D',
        'item_id': CA0577_GO_TARGET_ID,
        'page': 494,
        'source_id': 'go-dcgoem-portal-atual',
    }
    plan_provenance = plan.get('provenance', {})
    if (plan_provenance.get('target') != target
            or plan_provenance.get('delta') != "One target item's position area and matching sample component only."
            or plan_provenance.get('source_replacement_count') != 3260
            or plan_provenance.get('sample_replacement_count') != 49
            or plan_provenance.get('documentary_or_pedagogical_acceptance') is not False
            or plan_provenance.get('national_acceptance') is not False
            or composition.get('status') != 'composed_private'
            or composition.get('candidate_manifest_sha256') != CA0577_MANIFEST_SHA
            or composition.get('candidate_publication') != CA0577_PUBLICATION
            or composition.get('base_manifest_sha256') != SUCCESSOR_MANIFEST_SHA
            or composition.get('base_publication') != SUCCESSOR_PUBLICATION
            or composition.get('plan_sha256') != CA0577_PLAN_SHA
            or composition.get('outside_target_bytes_equal') is not True
            or composition.get('outside_target_jsonl_sha256', {}).get('items') != 'fbc851bc431dd3b379bad6bd529a3d9d15c4fa41ded11e1248072f9924e83a27'
            or composition.get('outside_target_jsonl_sha256', {}).get('relations') != '7744067d56591e1d70eb5b44a17a7af94c7c6ae61d5c98d5cfb20d16a8ca4fcd'
            or composition.get('source_replacements') != [{
                'after_count': 3260, 'before_count': 3260,
                'before_jsonl_sha256': 'e539e68b3b31ee73bd879befc2830940371f973fec43e357d27c36571f3598db',
                'source_id': 'go-dcgoem-portal-atual'}]
            or composition.get('national_release_ready') is not False):
        raise ValueError('ca-0577 GO delta is not the exact reviewed p494 change')
    if (preservation.get('candidate_publication') != CA0577_PUBLICATION
            or preservation.get('candidate_manifest_sha256') != CA0577_MANIFEST_SHA
            or preservation.get('base_publication') != SUCCESSOR_PUBLICATION
            or preservation.get('base_manifest_sha256') != SUCCESSOR_MANIFEST_SHA
            or preservation.get('plan_sha256') != CA0577_PLAN_SHA
            or preservation.get('outside_target_bytes_equal') is not True
            or preservation.get('source_replacements') != composition.get('source_replacements')
            or preservation.get('inputs', {}).get('data/raw/GO/go-dcgoem-portal-atual.pdf') != CA0577_GO_PDF_SHA):
        raise ValueError('ca-0577 preservation receipt does not attest the pinned delta')


def _validate_ca0577_se_items(items, mappings):
    """Check the exact reviewed SE Linguagens records in a child item stream."""
    found = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        code = item.get('code')
        if (item.get('source_id') == SOURCE and isinstance(code, str)
                and (code.startswith('EM13LGG') or code.startswith('EM13LP'))):
            item_id = item.get('id')
            if item_id in found:
                raise ValueError('duplicate SE record ID in ca-0577 shard')
            found[item_id] = item
    if set(found) != set(mappings) or len(found) != EXPECTED_TOTAL:
        raise ValueError('ca-0577 SE shard does not preserve the exact 107 reviewed IDs')
    for item_id, item in found.items():
        row = mappings[item_id]
        if (item.get('source_id') != SOURCE or item.get('uf') != SOURCE_UF
                or item.get('code') != row['code']
                or not isinstance(item.get('text'), str)
                or _digest(item['text'].encode('utf-8')) != row['text_sha256']
                or _item_digest(item) != row['object_sha256']
                or _canonical_digest(item.get('positions')) != row['positions_sha256']
                or not any(isinstance(e, dict) and e.get('source_id') == SOURCE
                           and e.get('page') == row['page'] and e.get('locator') == row['locator']
                           and isinstance(e.get('excerpt'), str) and e['excerpt'].strip()
                           for e in item.get('evidence', []))):
            raise ValueError(f'ca-0577 SE record preimage/evidence mismatch: {item_id}')
    return found


def _verify_ca0577_go_item_delta(before_rows, after_rows):
    """Require the exact 3260-ID GO replacement with only the pinned p494 edit."""
    before_by_id = {row.get('id'): row for row in before_rows if isinstance(row, dict)}
    after_by_id = {row.get('id'): row for row in after_rows if isinstance(row, dict)}
    if (len(before_by_id) != 3260 or len(after_by_id) != 3260
            or set(before_by_id) != set(after_by_id)):
        raise ValueError('GO p494 replacement changed source record membership')
    changed = [item_id for item_id in before_by_id if before_by_id[item_id] != after_by_id[item_id]]
    if changed != [CA0577_GO_TARGET_ID]:
        raise ValueError('GO p494 replacement differs outside the one pinned target')
    old, new = before_by_id[CA0577_GO_TARGET_ID], after_by_id[CA0577_GO_TARGET_ID]
    old_positions, new_positions = old.get('positions'), new.get('positions')
    expected_new = json.loads(json.dumps(old, ensure_ascii=False))
    if (not isinstance(old_positions, list) or len(old_positions) != 1
            or not isinstance(new_positions, list) or len(new_positions) != 1
            or old_positions[0].get('stage') != 'EM' or old_positions[0].get('area') is not None
            or new_positions[0].get('stage') != 'EM'
            or new_positions[0].get('area') != 'Ciências Humanas e Sociais Aplicadas'
            or new_positions[0].get('component') != old_positions[0].get('component')):
        raise ValueError('GO p494 target positions do not match the reviewed area assignment')
    expected_new['positions'][0]['area'] = 'Ciências Humanas e Sociais Aplicadas'
    if (expected_new != new
            or _item_digest(old) != CA0577_GO_BEFORE_SHA
            or _item_digest(new) != CA0577_GO_AFTER_SHA
            or old.get('code') != 'GO-EMCH605D' or new.get('code') != 'GO-EMCH605D'
            or _digest(old.get('text', '').encode('utf-8')) != '49554ec6e70edcc584193e4f6d9e7bf31ca1b68c2a725b6fb44b7b5b5f751feb'
            or old.get('text') != new.get('text')):
        raise ValueError('GO p494 target changed beyond the reviewed position area')
    return True


def compile_ca0577_alias_reviewer(root, manifest_bytes):
    """Compile the LP-only alias for exact ca-0577 after validating both deltas."""
    root = Path(root)
    if _digest(manifest_bytes) != CA0577_MANIFEST_SHA:
        raise ValueError('unreviewed ca-0577 manifest bytes')
    manifest = json.loads(manifest_bytes)
    plan_bytes = (root / CA0577_PLAN_PATH).read_bytes()
    composition_bytes = (root / CA0577_REPORT_PATH).read_bytes()
    preservation_bytes = (root / CA0577_PRESERVATION_PATH).read_bytes()
    for payload, expected, label in (
        (plan_bytes, CA0577_PLAN_SHA, 'GO p494 plan'),
        (composition_bytes, CA0577_REPORT_SHA, 'GO p494 composition report'),
        (preservation_bytes, CA0577_PRESERVATION_SHA, 'GO p494 preservation report')):
        if _digest(payload) != expected:
            raise ValueError(f'unreviewed ca-0577 {label}')
    _validate_ca0577_delta(manifest, json.loads(plan_bytes),
                           json.loads(composition_bytes), json.loads(preservation_bytes))

    proof_dir = root / 'var/jobs/em-national-20261116-r1/reviews'
    census_bytes = (proof_dir / 'se-lgg-source-census-p22-89-luna-v1.json').read_bytes()
    scope_bytes = (proof_dir / 'se-lgg-lp-scope-peer-luna-v1.json').read_bytes()
    portability_bytes = (root / PORTABILITY_PATH).read_bytes()
    audit_bytes = (root / PORTABILITY_AUDIT_PATH).read_bytes()
    # The proof is anchored to ca-a0ac; validate that full review first, then
    # rebind its 107 exact preimages against the SE shard actually pinned by
    # ca-0577. The manifest/parent and shard checks above prevent sibling reuse.
    base_manifest = (root / 'data/bundles/em-rs-chsa-source-successor-20261118-exec-r1/snapshot.manifest.json').read_bytes()
    if _digest(base_manifest) != SUCCESSOR_MANIFEST_SHA:
        raise ValueError('ca-0577 parent manifest bytes are unavailable or stale')
    base_manifest_obj = json.loads(base_manifest)
    base_go_parts = [part for part in base_manifest_obj.get('parts', [])
                     if isinstance(part, dict) and part.get('path') == CA0577_GO_BASE_SHARD_PATH]
    if (len(base_go_parts) != 1 or base_go_parts[0].get('kind') != 'items'
            or base_go_parts[0].get('sha256') != CA0577_GO_BASE_SHARD_SHA):
        raise ValueError('ca-0577 GO preimage shard is absent from the exact parent manifest')
    base_reviewer = compile_successor_alias_reviewer(
        base_manifest, census_bytes, scope_bytes, portability_bytes, audit_bytes)
    mappings = _validate_successor_rows(
        base_manifest_obj, json.loads(census_bytes), json.loads(scope_bytes),
        json.loads(portability_bytes), json.loads(audit_bytes))

    se_parts = [part for part in manifest.get('parts', [])
                if isinstance(part, dict) and part.get('path') == SHARED_SE_SHARD]
    se_payload = (root / SHARED_SE_SHARD).read_bytes()
    if len(se_parts) != 1 or _digest(se_payload) != CA0577_SE_SUCCESSOR_SHARD_SHA:
        raise ValueError('ca-0577 SE shard bytes do not match exact reviewed parent shard')
    se_items = []
    with gzip.open(root / SHARED_SE_SHARD, 'rt', encoding='utf-8') as stream:
        for line in stream:
            item = json.loads(line)
            code = item.get('code') if isinstance(item, dict) else None
            if (item.get('source_id') == SOURCE and isinstance(code, str)
                    and (code.startswith('EM13LGG') or code.startswith('EM13LP'))):
                se_items.append(item)
    _validate_ca0577_se_items(se_items, mappings)
    source = next((row for row in manifest.get('sources', [])
                   if isinstance(row, dict) and row.get('id') == SOURCE), None)
    parent_source = next((row for row in base_manifest_obj.get('sources', [])
                          if isinstance(row, dict) and row.get('id') == SOURCE), None)
    if (source is None or parent_source is None
            or _canonical_digest(source) != _canonical_digest(parent_source)):
        raise ValueError('ca-0577 SE source metadata differs from reviewed parent')
    replacement_path = root / 'var/jobs/em-go-p494-compose-real-20261118-r2/staging/source-replacement.jsonl'
    replacement_bytes = replacement_path.read_bytes()
    replacement_pin = next((row for row in json.loads(plan_bytes).get('source_replacements', [])
                            if row.get('source_id') == 'go-dcgoem-portal-atual'), None)
    if (replacement_pin is None or _digest(replacement_bytes) != replacement_pin.get('sha256')
            or replacement_pin.get('sha256') != '289d7e2224b11cc1f9f8d01356c64718f1cba195dedd21bc688438d90a88e6c4'):
        raise ValueError('GO p494 source replacement bytes do not match composition plan')
    go_rows = [json.loads(line) for line in replacement_bytes.splitlines() if line]
    go_by_id = {row.get('id'): row for row in go_rows if isinstance(row, dict)}
    target_item = go_by_id.get(CA0577_GO_TARGET_ID)
    if (len(go_rows) != 3260 or len(go_by_id) != 3260 or target_item is None
            or target_item.get('code') != 'GO-EMCH605D'
            or target_item.get('source_id') != 'go-dcgoem-portal-atual'
            or _item_digest(target_item) != CA0577_GO_AFTER_SHA
            or _digest(target_item.get('text', '').encode('utf-8')) != '49554ec6e70edcc584193e4f6d9e7bf31ca1b68c2a725b6fb44b7b5b5f751feb'
            or not isinstance(target_item.get('positions'), list)
            or len(target_item['positions']) != 1
            or target_item['positions'][0].get('stage') != 'EM'
            or target_item['positions'][0].get('area') != 'Ciências Humanas e Sociais Aplicadas'):
        raise ValueError('GO p494 output does not match the exact pinned target preimage')
    base_go_path = root / CA0577_GO_BASE_SHARD_PATH
    base_go_bytes = base_go_path.read_bytes()
    if _digest(base_go_bytes) != CA0577_GO_BASE_SHARD_SHA:
        raise ValueError('ca-0577 base GO shard bytes differ from the reviewed parent input')
    base_go_raw = []
    with gzip.open(base_go_path, 'rb') as stream:
        for line in stream:
            if json.loads(line).get('source_id') == 'go-dcgoem-portal-atual':
                base_go_raw.append(line)
    if _digest(b''.join(base_go_raw)) != CA0577_GO_BASE_SOURCE_JSONL_SHA:
        raise ValueError('ca-0577 base GO records do not match the pinned old preimage set')
    _verify_ca0577_go_item_delta([json.loads(line) for line in base_go_raw], go_rows)
    go_shard_path = next(part['path'] for part in manifest['parts']
                         if part.get('path') == 'data/bundles/em-go-p494-position-ca-a0ac-20261118-r5/items-rewrite-4e3bb255ea332b0a.jsonl.gz')
    actual_go_rows = []
    with gzip.open(root / go_shard_path, 'rb') as stream:
        for line in stream:
            if json.loads(line).get('source_id') == 'go-dcgoem-portal-atual':
                actual_go_rows.append(line)
    if b''.join(actual_go_rows) != replacement_bytes:
        raise ValueError('ca-0577 GO shard differs from the exact pinned 3260-row replacement')

    # Reuse the existing item/source callback, now bound to child-identical SE
    # records. No position rewriting or local-component widening is introduced.
    return base_reviewer


def compile_manifest_alias_reviewer(root, manifest_bytes):
    """Route only the exact reviewed manifests; unknown identities get no alias."""
    root = Path(root)
    manifest_sha = _digest(manifest_bytes)
    if manifest_sha == BASE_MANIFEST_SHA:
        review_dir = root / 'var/jobs/em-national-20261116-r1/reviews'
        return compile_alias_reviewer(
            manifest_bytes,
            (review_dir / 'se-lgg-source-census-p22-89-luna-v1.json').read_bytes(),
            (review_dir / 'se-lgg-lp-scope-peer-luna-v1.json').read_bytes(),
        )
    if manifest_sha == SUCCESSOR_MANIFEST_SHA:
        review_dir = root / 'var/jobs/em-national-20261116-r1/reviews'
        return compile_successor_alias_reviewer(
            manifest_bytes,
            (review_dir / 'se-lgg-source-census-p22-89-luna-v1.json').read_bytes(),
            (review_dir / 'se-lgg-lp-scope-peer-luna-v1.json').read_bytes(),
            (root / PORTABILITY_PATH).read_bytes(),
            (root / PORTABILITY_AUDIT_PATH).read_bytes(),
        )
    if manifest_sha == CA0577_MANIFEST_SHA:
        return compile_ca0577_alias_reviewer(root, manifest_bytes)
    return None


def _manifest_has_language_census(manifest, expected_ids):
    sources = [source for source in manifest.get('sources', [])
               if isinstance(source, dict) and source.get('id') == SOURCE]
    if len(sources) != 1 or sources[0].get('uf') != SOURCE_UF:
        return False
    if (not isinstance(sources[0].get('stage_component_inventory'), dict)
            or sources[0]['stage_component_inventory'].get('EM') != list(DECLARED_AREAS)):
        return False
    matches = [census for census in sources[0].get('progressive_census', [])
               if isinstance(census, dict) and census.get('stage') == 'EM'
               and census.get('component') == AREA]
    if len(matches) != 1:
        return False
    census = matches[0]
    if (census.get('artifact_sha256') != PDF_SHA
            or census.get('independent_of_extraction') is not True
            or not isinstance(census.get('method'), str) or not census['method'].strip()
            or not isinstance(census.get('reviewer'), str) or not census['reviewer'].strip()
            or not isinstance(census.get('units'), list) or not census['units']):
        return False
    seen = []
    for unit in census['units']:
        if not isinstance(unit, dict):
            return False
        ids = unit.get('item_ids')
        count = unit.get('expected_learning_count')
        page_start, page_end = unit.get('page_start'), unit.get('page_end')
        evidence_page = unit.get('evidence_page')
        if (not isinstance(ids, list) or not ids or type(count) is not int
                or count != len(ids) or any(not isinstance(value, str) or not value for value in ids)
                or type(page_start) is not int or type(page_end) is not int
                or type(evidence_page) is not int or page_start < 1 or page_end < page_start
                or not page_start <= evidence_page <= page_end
                or not isinstance(unit.get('label'), str) or not unit['label'].strip()
                or not isinstance(unit.get('excerpt'), str) or not unit['excerpt'].strip()
                or not isinstance(unit.get('stratum'), str) or not unit['stratum'].strip()):
            return False
        seen.extend(ids)
    return len(seen) == len(set(seen)) and set(seen) == expected_ids


def compile_alias_reviewer(manifest_bytes, source_census_bytes, scope_review_bytes):
    """Compile the reviewed EM alias; reject stale or incomplete proof inputs."""
    if (_digest(source_census_bytes) != SOURCE_CENSUS_SHA
            or _digest(scope_review_bytes) != SCOPE_REVIEW_SHA):
        raise ValueError('unreviewed SE EM language-scope evidence')
    manifest = json.loads(manifest_bytes)
    census_review = json.loads(source_census_bytes)
    scope_review = json.loads(scope_review_bytes)
    manifest_digest = _digest(manifest_bytes)
    if (manifest.get('id') != BASE_PUBLICATION
            or manifest.get('content_identity', {}).get('sha256') != BASE_CONTENT_SHA):
        raise ValueError('unreviewed candidate content identity')
    if manifest_digest != BASE_MANIFEST_SHA:
        # A metadata-only successor may retain the exact reviewed item content.
        # In that case, require its source metadata to carry the complete 107
        # item area census before enabling the alias.
        sources = [source for source in manifest.get('sources', [])
                   if isinstance(source, dict) and source.get('id') == SOURCE]
        matches = ([census for census in sources[0].get('progressive_census', [])
                    if isinstance(census, dict) and census.get('stage') == 'EM'
                    and census.get('component') == AREA] if len(sources) == 1 else [])
        if len(matches) != 1:
            raise ValueError('successor manifest lacks one SE Linguagens census')
    census_inputs = census_review.get('input_hashes', {})
    if (census_inputs.get('candidate_manifest', {}).get('sha256') != BASE_MANIFEST_SHA
            or census_inputs.get('source_pdf', {}).get('sha256') != PDF_SHA
            or census_review.get('summary', {}).get('complete_visual_FGB_learning_occurrences') != EXPECTED_TOTAL
            or census_review.get('summary', {}).get('EM13LGG_occurrences') != EXPECTED_LGG
            or census_review.get('summary', {}).get('EM13LP_occurrences') != EXPECTED_LP
            or census_review.get('summary', {}).get('source_only') != 0
            or census_review.get('summary', {}).get('candidate_only') != 0
            or census_review.get('summary', {}).get('ambiguous') != 0):
        raise ValueError('source census identity or counts changed')
    if (scope_review.get('review_status') != 'scope_classification_peer_complete_detached_no_acceptance'
            or scope_review.get('verified_inputs', {}).get('source_pdf', {}).get('sha256') != PDF_SHA
            or scope_review.get('verified_inputs', {}).get('source_first_census', {}).get('sha256') != SOURCE_CENSUS_SHA
            or scope_review.get('verified_inputs', {}).get('candidate_manifest', {}).get('sha256') != BASE_MANIFEST_SHA
            or scope_review.get('count_reconciliation', {}).get('acceptance_granted') is not False
            or scope_review.get('count_reconciliation', {}).get('four_declared_components_preserved') is not True):
        raise ValueError('scope review identity or decision changed')

    mappings = {}
    counts = {'EM13LGG': 0, 'EM13LP': 0}
    occurrences = census_review.get('occurrences')
    if not isinstance(occurrences, list) or len(occurrences) != EXPECTED_TOTAL:
        raise ValueError('invalid source-first occurrence list')
    for occurrence in occurrences:
        source_row = occurrence.get('source') if isinstance(occurrence, dict) else None
        candidate = occurrence.get('current_candidate') if isinstance(occurrence, dict) else None
        if (occurrence.get('disposition') != 'mapped_source_occurrence'
                or not isinstance(source_row, dict) or not isinstance(candidate, dict)
                or source_row.get('visually_classified_part') != 'FGB'
                or source_row.get('source_kind') != 'habilidade'):
            raise ValueError('source census contains an unbound or non-FGB occurrence')
        code = candidate.get('code')
        if isinstance(code, str) and code.startswith('EM13LGG'):
            family = 'EM13LGG'
        elif isinstance(code, str) and code.startswith('EM13LP'):
            family = 'EM13LP'
        else:
            raise ValueError('unexpected code family in Linguagens census')
        ident = candidate.get('item_id')
        text_sha = candidate.get('text_sha256')
        page = source_row.get('physical_pdf_page')
        locator = source_row.get('table_row_cell_locator')
        if (not isinstance(ident, str) or not ident or ident in mappings
                or candidate.get('publication') != BASE_PUBLICATION
                or source_row.get('source_slice_record_id') != ident
                or source_row.get('normalized_code_for_matching') != code
                or source_row.get('source_text_sha256') != text_sha
                or not isinstance(candidate.get('candidate_object_sha256'), str)
                or not re.fullmatch(r'[0-9a-f]{64}', candidate['candidate_object_sha256'])
                or not isinstance(text_sha, str) or not re.fullmatch(r'[0-9a-f]{64}', text_sha)
                or type(page) is not int or page < 1
                or not isinstance(locator, str) or not locator.strip()
                or candidate.get('position_stage') != ['EM']
                or candidate.get('position_area') != [AREA]):
            raise ValueError('invalid or duplicate source-to-candidate mapping')
        counts[family] += 1
        mappings[ident] = {
            'family': family,
            'code': code,
            'text_sha256': text_sha,
            'candidate_object_sha256': candidate['candidate_object_sha256'],
            'page': page,
            'locator': locator,
        }
    if counts != {'EM13LGG': EXPECTED_LGG, 'EM13LP': EXPECTED_LP}:
        raise ValueError('unexpected Linguagens occurrence family counts')
    if manifest_digest != BASE_MANIFEST_SHA and not _manifest_has_language_census(manifest, set(mappings)):
        raise ValueError('successor Linguagens census differs from reviewed source IDs')

    def reviewed_assignment(item, source):
        if (not isinstance(item, dict) or not isinstance(source, dict)
                or source.get('id') != SOURCE or source.get('uf') != SOURCE_UF
                or source.get('sha256') != PDF_SHA or item.get('source_id') != SOURCE
                or item.get('uf') != SOURCE_UF):
            return None
        row = mappings.get(item.get('id'))
        if row is None or row['family'] != 'EM13LP':
            return None
        text = item.get('text')
        if (not isinstance(text, str) or item.get('code') != row['code']
                or _digest(text.encode('utf-8')) != row['text_sha256']
                or _item_digest(item) != row['candidate_object_sha256']):
            return None
        positions = item.get('positions')
        if not isinstance(positions, list) or len(positions) != 1 or not isinstance(positions[0], dict):
            return None
        position = positions[0]
        if (position.get('stage') != 'EM' or position.get('component') != LOCAL_COMPONENT
                or position.get('area') != AREA):
            return None
        evidence = [entry for entry in item.get('evidence', []) if isinstance(entry, dict)
                    and entry.get('source_id') == SOURCE and entry.get('page') == row['page']
                    and entry.get('locator') == row['locator']
                    and isinstance(entry.get('excerpt'), str) and entry['excerpt'].strip()]
        if not evidence:
            return None
        return ('EM', AREA)

    return reviewed_assignment
