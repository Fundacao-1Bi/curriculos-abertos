"""Explicit source-label aliases must preserve source evidence and item content."""
import copy
import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ingest import apply_stage_component_position_aliases, finalize_items, validate_position_contexts


ROOT = Path(__file__).resolve().parents[2]
AUDIT = 'docs/evidence/source-audit-sp-whole/sp-eief/primary-census.json'
AUDIT_SHA = hashlib.sha256((ROOT / AUDIT).read_bytes()).hexdigest()
RAW = 'TRAÇOS, SONS. CORES E FORMAS'
CANONICAL = 'Traços, sons, cores e formas'


def fixture_source():
    source_sha = 'a' * 64
    evidence = {
        'stage': 'EI', 'components': [CANONICAL], 'source_component_labels': [RAW],
        'source_pages': [49, 50], 'excerpt': RAW,
        'scope_note': 'Exact heading; component association only.',
        'artifact_sha256': source_sha, 'evidence_source': AUDIT,
        'evidence_source_sha256': AUDIT_SHA,
    }
    return {
        'id': 'sp-fixture', 'sha256': source_sha, 'stages': ['EI'],
        'stage_component_inventory': {'EI': [CANONICAL]},
        'stage_component_inventory_evidence': [evidence],
        'stage_component_position_aliases': [{
            'stage': 'EI', 'source_component_label': RAW,
            'canonical_component': CANONICAL,
            'stage_component_inventory_evidence_index': 0,
        }],
    }


class StageComponentPositionAliases(unittest.TestCase):
    def test_explicit_alias_changes_only_component_and_preserves_source_anchor(self):
        source = fixture_source()
        validate_position_contexts(source)
        item = {
            'id': 'fixture-item', 'code': 'EIO2TS04', 'text': 'Texto literal preservado.',
            'evidence': [{'source_id': 'sp-fixture', 'page': 49, 'excerpt': '(EIO2TS04)'}],
            'positions': [{'stage': 'EI', 'component': RAW, 'position_origin': 'explicit_original_age_column_header_and_table_continuation', 'years': None}],
        }
        before = copy.deepcopy(item)
        apply_stage_component_position_aliases(item, source)
        position = item['positions'][0]
        self.assertEqual(position['component'], CANONICAL)
        self.assertEqual(position['position_component_source_label'], RAW)
        self.assertEqual(position['position_component_mapping_evidence']['source_pages'], [49, 50])
        self.assertEqual(position['position_origin'], before['positions'][0]['position_origin'])
        self.assertEqual({key: item[key] for key in ('id', 'code', 'text', 'evidence')}, {key: before[key] for key in ('id', 'code', 'text', 'evidence')})

    def test_unlisted_or_nonexplicit_labels_are_never_guessed(self):
        source = fixture_source()
        item = {'positions': [{'stage': 'EI', 'component': 'Traços sons cores formas', 'position_origin': 'explicit_source_header'}]}
        original = copy.deepcopy(item)
        apply_stage_component_position_aliases(item, source)
        self.assertEqual(item, original)
        item['positions'][0]['component'] = RAW
        item['positions'][0]['position_origin'] = 'national_code_convention'
        with self.assertRaisesRegex(ValueError, 'explicit original position'):
            apply_stage_component_position_aliases(item, source)

    def test_alias_target_and_primary_evidence_are_validated_before_use(self):
        source = fixture_source()
        source['stage_component_position_aliases'][0]['canonical_component'] = 'Outra área'
        with self.assertRaisesRegex(ValueError, 'outside the current source inventory'):
            validate_position_contexts(source)
        source = fixture_source()
        source['stage_component_inventory_evidence'][0]['source_component_labels'] = ['Outra âncora']
        with self.assertRaisesRegex(ValueError, 'does not match its source label'):
            validate_position_contexts(source)

    def test_documented_em_page_section_context_assigns_only_the_named_scope(self):
        source = {
            'id': 'sp-em-fixture', 'uf': 'SP', 'stages': ['EM'], 'components': ['Língua Portuguesa'],
            'stage_component_inventory': {'EM': ['Língua Portuguesa']},
            'position_contexts': [{
                'page_start': 68, 'page_end': 72, 'stage': 'EM',
                'component': 'Língua Portuguesa', 'area': 'Linguagens e suas Tecnologias',
                'years': None, 'year_label': None, 'age_group': None, 'period': None,
                'evidence': {'source_id': 'sp-em-fixture', 'page': 68, 'excerpt': 'O componente curricular LÍNGUA PORTUGUESA deve ser oferecido nos três anos do Ensino Médio.'},
                'position_note': 'Physical pages 68-72 are the explicitly titled Língua Portuguesa section.',
            }],
        }
        item = {
            'source_id': 'sp-em-fixture', 'uf': 'SP', 'curriculum_id': 'sp-fixture',
            'code': None, 'text': 'Texto documental.', 'normalized_text': 'texto documental.',
            'editorial_note': None, 'kind': 'secao_normativa', 'parent_id': None,
            'positions': [], 'evidence': [{'source_id': 'sp-em-fixture', 'page': 68, 'excerpt': 'O componente curricular LÍNGUA PORTUGUESA deve ser oferecido nos três anos do Ensino Médio.', 'locator': 'page-section'}],
            'extraction_revision': 'fixture', 'review_events': [],
        }
        result = finalize_items([item], [source])[0]
        self.assertEqual(result['positions'][0]['stage'], 'EM')
        self.assertEqual(result['positions'][0]['component'], 'Língua Portuguesa')
        self.assertEqual(result['positions'][0]['area'], 'Linguagens e suas Tecnologias')
        self.assertEqual(result['positions'][0]['position_origin'], 'source_document_context')
        self.assertEqual(result['evidence'], item['evidence'])


if __name__ == '__main__':
    unittest.main()
