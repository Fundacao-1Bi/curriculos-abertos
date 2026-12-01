"""Source-specific TO EI position proof; no inference from objective codes.

Requires a complete primary-page census and independently reviewed risk pages.
This never establishes text equivalence or installs a sample in a bundle.

``no_intervening_scope_boundary`` means no competing field heading between the
field anchor and the objective, and no competing age heading between the age
anchor and the objective. Other age bands may occur between the field heading
and the objective's own age heading; these are expected, not contradictory.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

from progressive_to_equivalence import _read

_PDF = '42b3e65fce43bf993518bb6e0426d90ab8069c5ec319906b1ffcdbc87d35d3bc'
_CENSUS = 'd18c1d7082429a50544412e7bb16927d4e2c1750a8542e1b4b073b86d2abef4d'
_PLAN = '4a6a1205406f3612f068f1b08bdec2425d4d4f834d735fcc292d5b7429c83e7d'
# A sample cannot appoint its own reviewer; this is an independently reviewed
# automated position report, restricted by its pinned plan to fifteen samples.
_TRUSTED_REVIEWS = frozenset({'9107d3d062c32e569338457b6d4c2eee8cf83a31711ac6b848dd233ad0830322'})
_AGES = {
    'Bebês (zero a 1 ano e 6 meses)': ('Bebês', 0, 18),
    'Crianças bem pequenas (1 ano e 7 meses a 3 anos e 11 meses)': ('Crianças bem pequenas', 19, 47),
    'Crianças pequenas (4 anos a 5 anos e 11 meses)': ('Crianças pequenas', 48, 71),
}

def _norm(s):
    return ' '.join(s.split())

def _one(rows, predicate):
    found = [r for r in rows if predicate(r)]
    if len(found) != 1:
        raise ValueError('ambiguous or absent source record')
    return found[0]

def make_to_position_reviewer(root):
    root = Path(root).resolve()
    def verify(item, source, sample):
        try:
            proof = sample.get('position_attestation')
            if (not isinstance(proof, dict) or set(proof) != {'version', 'denominator', 'sample_plan', 'dossier', 'review'}
                or any(not isinstance(proof.get(k), dict) for k in ('denominator', 'sample_plan', 'dossier', 'review'))
                or proof['version'] != 'to-multipage-position/1'
                or source.get('id') != 'to-dct-ei' or source.get('uf') != 'TO' or source.get('sha256') != _PDF
                or item.get('source_id') != 'to-dct-ei' or item.get('uf') != 'TO'
                or item.get('kind') != 'objetivo_aprendizagem' or sample.get('source_id') != 'to-dct-ei'
                or sample.get('uf') != 'TO' or sample.get('artifact_sha256') != _PDF
                or sample.get('item_id') != item.get('id') or sample.get('code') != item.get('code')
                or not isinstance(item.get('text'), str)
                or sample.get('text_sha256') != hashlib.sha256(item['text'].encode()).hexdigest()
                or proof['denominator'].get('sha256') != _CENSUS or proof['sample_plan'].get('sha256') != _PLAN
                or proof['review'].get('sha256') not in _TRUSTED_REVIEWS):
                return False
            blobs = {name: _read(root, proof[name]) for name in ('denominator', 'sample_plan', 'dossier', 'review')}
            pdf_bytes = _read(root, {'path': source.get('local_path'), 'sha256': _PDF})
            census, plan, dossier, review = (json.loads(blobs[k]) for k in ('denominator', 'sample_plan', 'dossier', 'review'))
            if (census.get('source_id') != source['id'] or census.get('artifact_sha256') != _PDF
                or plan.get('source_id') != source['id'] or plan.get('source_pdf_sha256') != _PDF
                or dossier.get('pdf_sha256') != _PDF or dossier.get('sample_plan_sha256') != _PLAN
                or review.get('schema') != 'curriculos/to-position-scope-review-v1'
                or review.get('review_method') != 'independent-targeted-visual-scope-v1'
                or review.get('verdict') != 'scope_confirmed' or review.get('actor_type') not in ('human', 'automated')
                or not isinstance(review.get('actor_id'), str) or not review['actor_id'].strip()
                or review.get('pdf_sha256') != _PDF or review.get('denominator_sha256') != _CENSUS
                or review.get('sample_plan_sha256') != _PLAN
                or review.get('dossier_sha256') != proof['dossier']['sha256']):
                return False
            creators = {e.get('actor_id') for e in item.get('review_events', []) if isinstance(e, dict)}
            creators.add(item.get('actor_id'))
            # The page dossier was produced by this actor, independently of the
            # source extractor; it cannot review its own scope assertions.
            if review['actor_id'] in creators or review['actor_id'] == 'codex:/root/to_apply' or not any(creators):
                return False
            planned = _one(plan['samples'], lambda s: s.get('item_id') == item['id'])
            reviewed = _one(review['samples'], lambda s: s.get('item_id') == item['id'])
            case = _one(dossier['samples'], lambda s: s.get('item_id') == item['id'])
            if (sample.get('code') != planned['code'] or sample.get('stage') != 'EI'
                or sample.get('stage') != planned['stage'] or sample.get('component') != planned['component']
                or sample.get('page') != planned['page'] or sample.get('text_sha256') != planned['expected_text_sha256']
                or item.get('positions') != planned['positions'] or item.get('evidence') != planned['source_literal_evidence']
                or case.get('positions') != item['positions'] or case.get('body_evidence') != item['evidence']):
                return False
            pos = _one(item['positions'], lambda p: p.get('stage') == 'EI' and p.get('component') == sample['component'])
            group, low, high = _AGES[pos['age_label']]
            if (type(pos.get('age_min_months')) is not int or type(pos.get('age_max_months')) is not int
                or (pos.get('age_group'), pos.get('age_min_months'), pos.get('age_max_months')) != (group, low, high)):
                return False
            field_e, age_e = pos['position_evidence']['field'], pos['position_evidence']['age']
            field_page, age_page, body_page = field_e['page'], age_e['page'], sample['page']
            if (field_e['excerpt'] != sample['component'] or age_e['excerpt'] != pos['age_label']
                or field_e['source_id'] != source['id'] or age_e['source_id'] != source['id']
                or type(field_page) is not int or type(age_page) is not int or type(body_page) is not int
                or not 54 <= field_page <= age_page == body_page <= 99):
                return False
            sequence = list(range(field_page, body_page + 1))
            expected = {'code': item['code'], 'field_page': field_page, 'age_page': age_page, 'body_page': body_page,
                        'component': sample['component'], 'age_label': pos['age_label'], 'age_months': [low, high],
                        'field_to_sample_pages': sequence, 'verdict': 'no_intervening_scope_boundary'}
            if (any(reviewed.get(k) != v for k, v in expected.items()) or case.get('field_to_sample_pages') != sequence
                or not isinstance(reviewed.get('rationale'), str) or not reviewed['rationale'].strip()):
                return False
            field = _one(census['fields'], lambda c: c.get('page') == field_page and _norm(c.get('text', '')) == _norm(sample['component']))
            age = _one(census['age_headers'], lambda c: c.get('page') == age_page and _norm(c.get('text', '')) == _norm(pos['age_label']) and c.get('field') == sample['component'])
            cells = [c for c in census['learning_cells'] if c.get('page') == body_page and c.get('code_context') == item['code'] and c.get('field') == sample['component'] and c.get('age_header_cell_id') == age['cell_id']]
            if not cells or not all(any(_norm(e['excerpt']) == _norm(c['text']) for c in cells) for e in item['evidence']):
                return False
            # The census covers every intervening page; peer review targets the
            # boundary and body pages and any other identified risks.
            if any((field_page, field['bbox'][1]) < (c['page'], c['bbox'][1]) < (body_page, cells[0]['bbox'][1]) and c.get('text') != sample['component'] for c in census['fields']):
                return False
            if any((age_page, age['bbox'][1]) < (c['page'], c['bbox'][1]) < (body_page, cells[0]['bbox'][1]) and c.get('text') != pos['age_label'] for c in census['age_headers']):
                return False
            entries = reviewed['per_page_visual_review']
            if not isinstance(entries, list) or any(not isinstance(e, dict) for e in entries):
                return False
            visual_pages = [e.get('page') for e in entries]
            if (any(type(n) is not int or n not in sequence for n in visual_pages)
                or visual_pages != sorted(set(visual_pages)) or not {field_page, body_page}.issubset(visual_pages)):
                return False
            import pymupdf
            with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf:
                for page in sequence:
                    census_page = _one(census['pages'], lambda p: p.get('page') == page)
                    if hashlib.sha256(pdf[page - 1].get_text().encode()).hexdigest() != census_page.get('text_sha256'):
                        return False
                for e in entries:
                    page = e['page']; capture = dossier['pages'][str(page)]
                    pix = pdf[page - 1].get_pixmap(matrix=pymupdf.Matrix(1, 1), alpha=False)
                    digest = hashlib.sha256(pix.samples).hexdigest()
                    if (e.get('verdict') != 'visually_reviewed_for_scope_boundaries'
                        or e.get('rgb_samples_sha256') != digest or capture.get('rgb_samples_sha256') != digest):
                        return False
                for anchor in (field_e, age_e):
                    text = pdf[anchor['page'] - 1].get_text('text', clip=pymupdf.Rect(anchor['bbox']))
                    if _norm(anchor['excerpt']) not in _norm(text):
                        return False
                text = pdf[body_page - 1].get_text('text')
                if ('Educação Infantil' not in text or not all(
                    _norm(e['excerpt']) in _norm(pdf[body_page - 1].get_text('text', clip=pymupdf.Rect(e['bbox'])))
                    for e in item['evidence'])):
                    return False
            return True
        except (AttributeError, KeyError, TypeError, ValueError, OSError, RuntimeError, IndexError, json.JSONDecodeError):
            return False
    return verify
