"""A raster review is separate from a bare text hash and from extraction."""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from progressive_literal_attestation import verify_literal_attestation
from progressive_delivery import inspect_progressive


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


class LiteralAttestationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        path = self.root / 'source.pdf'
        doc = pymupdf.open()
        page = doc.new_page(width=300, height=200)
        page.insert_text((30, 25), 'Ensino Fundamental - Ciencias')
        page.insert_text((30, 60), 'C1 texto da aprendizagem')
        page.insert_text((30, 120), 'C2 outro item')
        doc.save(path)
        doc.close()
        digest = sha(path.read_bytes())
        self.source = {'id': 's', 'uf': 'SP', 'sha256': digest, 'local_path': 'source.pdf',
                       'stages': ['EF'], 'components': ['Ciências'], 'document_type': 'referencial_curricular'}
        header = {'source_id': 's', 'page': 1, 'bbox': [25, 12, 250, 30],
                  'excerpt': 'Ensino Fundamental - Ciencias'}
        self.item = {'id': 'i', 'source_id': 's', 'uf': 'SP', 'kind': 'habilidade',
                     'code': 'C1', 'text': 'texto da aprendizagem', 'actor_id': 'extractor',
                     'positions': [{'stage': 'EF', 'component': 'Ciências', 'position_evidence': [header]}],
                     'evidence': [{'source_id': 's', 'page': 1, 'bbox': [25, 45, 200, 70],
                                   'excerpt': 'texto da aprendizagem', 'method': 'raster-ocr'},
                                  {'source_id': 's', 'page': 1, 'bbox': [29, 48, 44, 63],
                                   'excerpt': 'C1', 'evidence_role': 'code_locator'}]}
        self.sample = {'item_id': 'i', 'source_id': 's', 'uf': 'SP', 'stage': 'EF',
                       'component': 'Ciências', 'code': 'C1', 'page': 1, 'artifact_sha256': digest,
                       'literal_text_in_page': True, 'text_sha256': sha(self.item['text'].encode())}
        box = [20, 40, 220, 80]
        def render_for(crop):
            with pymupdf.open(path) as pdf:
                pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(crop),
                                        colorspace=pymupdf.csRGB, alpha=False, annots=False)
                return {'method': 'pymupdf-rgb-144dpi-v1', 'width': pix.width, 'height': pix.height,
                        'samples_sha256': sha(pix.samples)}
        render = render_for(box)
        anchors = [{'role': role, 'value': value, **header, 'render': render_for(header['bbox'])}
                   for role, value in [('stage', 'EF'), ('component', 'Ciências')]]
        code = self.item['evidence'][1]
        anchors.append({'role': 'code', 'value': 'C1', **code, 'render': render_for(code['bbox'])})
        self.review = {'schema': 'curriculos/literal-visual-attestation-v1',
                       'method': 'independent-primary-region-visual-v1',
                       'verdict': 'literal_text_code_and_position_match', 'reviewed_on': '2026-11-05',
                       'actor_id': 'independent-reviewer', 'actor_type': 'automated', 'bbox': box,
                       'source_id': 's', 'artifact_sha256': digest, 'item_id': 'i', 'uf': 'SP',
                       'code': 'C1', 'text_sha256': self.sample['text_sha256'], 'page': 1,
                       'stage': 'EF', 'component': 'Ciências',
                       'positions_sha256': sha(canonical(self.item['positions'])),
                       'evidence_sha256': sha(canonical(self.item['evidence'])), 'render': render,
                       'anchors': anchors}
        self.scope = {'schema': 'curriculos/position-scope-review-v1',
                      'method': 'independent-primary-structure-scope-v1',
                      'actor_type': 'automated', 'actor_id': 'scope-reviewer', 'reviewed_on': '2026-11-05',
                      'source_id': 's', 'artifact_sha256': digest, 'item_id': 'i',
                      'text_sha256': self.sample['text_sha256'],
                      'positions_sha256': sha(canonical(self.item['positions'])),
                      'stage': 'EF', 'component': 'Ciências', 'entries': [
                          {'role': anchor['role'], 'value': anchor['value'], 'page': 1,
                           'anchor_bbox': anchor['bbox'], 'item_bbox': self.item['evidence'][0]['bbox'],
                           'scope_bbox': [20, 10, 250, 80], 'scope_render': render_for([20, 10, 250, 80]),
                           'verdict': 'anchor_applies_to_item_without_intervening_boundary',
                           'rationale': 'O cabeçalho e código identificam esta linha da tabela.'}
                          for anchor in anchors]}
        self.pin_scope()
        self.pin()

    def tearDown(self):
        self.temp.cleanup()

    def pin(self):
        data = canonical(self.review)
        (self.root / 'review.json').write_bytes(data)
        self.sample['literal_attestation'] = {'path': 'review.json', 'sha256': sha(data)}

    def pin_scope(self):
        data = canonical(self.scope)
        (self.root / 'scope.json').write_bytes(data)
        self.review['scope_review'] = {'path': 'scope.json', 'sha256': sha(data)}

    def check(self):
        return verify_literal_attestation(self.root, self.item, self.source, self.sample)

    def test_visual_attestation_validates_without_native_text_fallback(self):
        self.assertTrue(self.check())
        bundle = {'sources': [self.source], 'items': [self.item], 'verification': {'samples': [self.sample]}}
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: False,
                                     literal_attestation_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a))
        self.assertTrue(next(r for r in result['scope_readiness'] if r['stage'] == 'EF')['sampled'])
        self.assertTrue(any(r['method'] == 'independent-primary-region-visual-v1' for r in result['sample_revalidations']))

    def test_multipage_scope_requires_every_reviewed_full_page(self):
        path = self.root / 'source.pdf'
        doc = pymupdf.open()
        first = doc.new_page(width=300, height=200)
        first.insert_text((30, 25), 'Ensino Fundamental - Ciencias')
        second = doc.new_page(width=300, height=200)
        second.insert_text((30, 60), 'C1 texto da aprendizagem')
        doc.save(path.with_name('next.pdf')); doc.close()
        path.write_bytes(path.with_name('next.pdf').read_bytes())
        digest = sha(path.read_bytes())
        self.source['sha256'] = self.sample['artifact_sha256'] = self.review['artifact_sha256'] = self.scope['artifact_sha256'] = digest
        self.sample['page'] = self.review['page'] = 2
        for e in self.item['evidence']:
            e['page'] = 2
        self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
        def render(page, box):
            with pymupdf.open(path) as pdf:
                pix = pdf[page-1].get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(box), colorspace=pymupdf.csRGB, alpha=False, annots=False)
                return {'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':sha(pix.samples)}
        self.review['render'] = render(2, self.review['bbox'])
        for anchor in self.review['anchors']:
            if anchor['role'] == 'code':
                anchor['page'] = 2
            anchor['render'] = render(anchor['page'], anchor['bbox'])
        self.scope.update(schema='curriculos/position-scope-review-v2', method='independent-multipage-structure-scope-v1')
        with pymupdf.open(path) as pdf:
            text_hashes = [sha(pdf[n].get_text().encode()) for n in (0, 1)]
        for entry in self.scope['entries']:
            entry['page'] = 2
            if entry['role'] != 'code':
                entry['pages'] = [{'page':n, 'verdict':'reviewed_for_scope_continuity', 'rationale':'Synthetic review',
                                   'headings': ([{'excerpt':'Ensino Fundamental - Ciencias', 'bbox':[25,12,250,30],
                                                  'assessment':'same_scope', 'rationale':'Synthetic heading review'}] if n == 1 else []),
                                   'column_rationale':'Synthetic column review', 'native_text_sha256':text_hashes[n-1],
                                   'render':render(n,[0,0,300,200])} for n in (1,2)]
            else:
                entry['scope_render'] = render(2, entry['scope_bbox'])
        self.pin_scope(); self.pin()
        self.assertTrue(self.check())
        original = copy.deepcopy(self.scope)
        for mutate in (lambda s:s['entries'][0]['pages'].pop(),
                       lambda s:s['entries'][0]['pages'].reverse(),
                       lambda s:s['entries'][0]['pages'][0].update(render={'samples_sha256':'0'*64}),
                       lambda s:s['entries'][0]['pages'][0].update(native_text_sha256='0'*64),
                       lambda s:s['entries'][0]['pages'][0].pop('headings'),
                       lambda s:s['entries'][0]['pages'][0].update(headings=[{'excerpt':'Arte','bbox':[25,12,250,30], 'assessment':'same_scope','rationale':'fake'}]),
                       lambda s:s['entries'][0]['pages'][0].update(verdict='intervening_boundary_detected'),
                       lambda s:s.update(actor_id='extractor')):
            self.scope = copy.deepcopy(original); mutate(self.scope); self.pin_scope(); self.pin()
            self.assertFalse(self.check())

    def test_position_only_multipage_body_requires_all_fragments_and_renders(self):
        path = self.root / 'source.pdf'
        doc = pymupdf.open(); first = doc.new_page(width=300, height=200)
        first.insert_text((30, 25), 'Ensino Fundamental - Ciencias')
        first.insert_text((30, 60), 'C1 texto da aprendizagem')
        second = doc.new_page(width=300, height=200); second.insert_text((30, 60), 'continua aqui')
        doc.save(path.with_name('next.pdf')); doc.close(); path.write_bytes(path.with_name('next.pdf').read_bytes())
        digest = sha(path.read_bytes())
        self.source['sha256'] = self.sample['artifact_sha256'] = self.review['artifact_sha256'] = self.scope['artifact_sha256'] = digest
        self.item['evidence'].append({'source_id':'s','page':2,'bbox':[25,45,200,70],'excerpt':'continua aqui'})
        self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
        def render(page, box):
            with pymupdf.open(path) as pdf:
                pix = pdf[page-1].get_pixmap(matrix=pymupdf.Matrix(2,2), clip=pymupdf.Rect(box), colorspace=pymupdf.csRGB, alpha=False, annots=False)
                return {'method':'pymupdf-rgb-144dpi-v1','width':pix.width,'height':pix.height,'samples_sha256':sha(pix.samples)}
        self.review['body_page_crops'] = [{'page':n,'bbox':[20,40,220,80], 'render':render(n,[20,40,220,80])} for n in (1,2)]
        self.review['render'] = render(1, self.review['bbox'])
        for a in self.review['anchors']: a['render'] = render(1, a['bbox'])
        self.scope.update(schema='curriculos/position-scope-review-v2',method='independent-multipage-structure-scope-v1')
        body=[e for e in self.item['evidence'] if e.get('evidence_role')!='code_locator']
        with pymupdf.open(path) as pdf: text_hashes=[sha(pdf[n].get_text().encode()) for n in (0,1)]
        for entry in self.scope['entries']:
            entry.update(page=2,item_fragments_sha256=sha(canonical(body)),pages=[
                {'page':n,'verdict':'reviewed_for_scope_continuity','rationale':'Synthetic','column_rationale':'Synthetic',
                 'headings':[], 'native_text_sha256':text_hashes[n-1], 'render':render(n,[0,0,300,200])} for n in (1,2)])
        self.review['verdict']='position_scope_match'; self.pin_scope(); self.pin()
        self.sample['position_attestation']=self.sample.pop('literal_attestation')
        def check(): return verify_literal_attestation(self.root,self.item,self.source,self.sample,position_only=True)
        self.assertTrue(check())
        original_review, original_scope, original_item = copy.deepcopy(self.review), copy.deepcopy(self.scope), copy.deepcopy(self.item)
        def repin():
            self.pin_scope(); self.pin(); self.sample['position_attestation']=self.sample.pop('literal_attestation')
        for mutate in (
            lambda: self.review['body_page_crops'].pop(),
            lambda: self.review['body_page_crops'][1]['render'].update(samples_sha256='0'*64),
            lambda: self.scope['entries'][0]['pages'].pop(),
            lambda: self.item['evidence'][-1].update(excerpt='alterado'),
            lambda: self.item['evidence'].reverse(),
            lambda: self.item['evidence'][-1].update(page=3),
        ):
            self.review, self.scope, self.item = copy.deepcopy(original_review), copy.deepcopy(original_scope), copy.deepcopy(original_item)
            mutate(); repin(); self.assertFalse(check())
        # Rehash all documentary bindings after reversing the fragments; a
        # stale hash alone must not be what rejects an impossible page order.
        self.review, self.scope, self.item = copy.deepcopy(original_review), copy.deepcopy(original_scope), copy.deepcopy(original_item)
        self.item['evidence'].reverse()
        self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
        reversed_body = [e for e in self.item['evidence'] if e.get('evidence_role') != 'code_locator']
        for entry in self.scope['entries']:
            entry['item_fragments_sha256'] = sha(canonical(reversed_body))
        repin(); self.assertFalse(check())
        self.review, self.scope, self.item = original_review, original_scope, original_item
        self.review['verdict']='literal_text_code_and_position_match'; self.pin_scope(); self.pin()
        self.assertFalse(verify_literal_attestation(self.root,self.item,self.source,self.sample))

    def test_bare_hash_or_changed_attestation_bytes_cannot_pass(self):
        self.sample.pop('literal_attestation')
        self.assertFalse(self.check())
        self.pin()
        (self.root / 'review.json').write_text('{}')
        self.assertFalse(self.check())

    def test_repinning_forged_binding_does_not_make_it_valid(self):
        original = copy.deepcopy(self.review)
        for field, value in [('artifact_sha256', '0' * 64), ('item_id', 'other'), ('code', 'C2'),
                             ('page', 2), ('stage', 'EI'), ('component', 'Arte'),
                             ('text_sha256', '1' * 64), ('positions_sha256', '2' * 64),
                             ('evidence_sha256', '3' * 64), ('actor_id', 'extractor'),
                             ('verdict', 'unreviewed')]:
            with self.subTest(field=field):
                self.review = copy.deepcopy(original)
                self.review[field] = value
                self.pin()
                self.assertFalse(self.check())
        self.review = original
        self.review['render']['samples_sha256'] = '0' * 64
        self.pin()
        self.assertFalse(self.check())

    def test_item_and_page_geometry_changes_are_rejected(self):
        self.item['text'] = 'outro texto'
        self.sample['text_sha256'] = sha(self.item['text'].encode())
        self.assertFalse(self.check())
        self.item['text'] = 'texto da aprendizagem'
        self.sample['text_sha256'] = sha(self.item['text'].encode())
        self.item['positions'][0]['component'] = 'Arte'
        self.assertFalse(self.check())
        self.item['positions'][0]['component'] = 'Ciências'
        self.review['bbox'] = [0, 0, 1, 1]
        self.pin()
        self.assertFalse(self.check())

    def test_hash_only_and_absent_review_does_not_bypass_the_gate(self):
        self.sample.pop('literal_attestation')
        bundle = {'sources': [self.source], 'items': [self.item], 'verification': {'samples': [self.sample]}}
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: False,
                                     literal_attestation_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a),
                                     position_reviewer=lambda *_: True)
        self.assertTrue(any(e['issue'] == 'sample_ocr_provenance_or_geometry_unverified' for e in result['errors']))

    def test_literal_text_without_documentary_position_proof_fails(self):
        self.sample.pop('literal_attestation')
        bundle = {'sources': [self.source], 'items': [self.item], 'verification': {'samples': [self.sample]}}
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: True,
                                     ocr_evidence_reviewer=lambda *_: True)
        self.assertTrue(any(e['issue'] == 'sample_position_unverified' for e in result['errors']))
        self.assertFalse(next(r for r in result['scope_readiness'] if r['stage'] == 'EF')['sampled'])

    def test_literal_fallback_can_use_independent_position_proof(self):
        self.sample.pop('literal_attestation')
        self.review['verdict'] = 'position_scope_match'
        data = canonical(self.review)
        (self.root / 'position.json').write_bytes(data)
        self.sample['position_attestation'] = {'path': 'position.json', 'sha256': sha(data)}
        bundle = {'sources': [self.source], 'items': [self.item], 'verification': {'samples': [self.sample]}}
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: True,
                                     ocr_evidence_reviewer=lambda *_: True,
                                     position_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a, position_only=True))
        self.assertTrue(next(r for r in result['scope_readiness'] if r['stage'] == 'EF')['sampled'])
        self.sample['position_attestation']['sha256'] = '0' * 64
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: True,
                                     ocr_evidence_reviewer=lambda *_: True,
                                     position_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a, position_only=True))
        self.assertTrue(any(e['issue'] == 'sample_position_attestation_invalid' for e in result['errors']))

    def test_enlarged_typographic_band_cannot_reuse_old_position_proof(self):
        # Simulate a lexical verifier accepting a repinned enlarged band that
        # captures C2 from a different row. The old scope proof is pinned to C1.
        self.sample.pop('literal_attestation')
        self.review['verdict'] = 'position_scope_match'
        data = canonical(self.review)
        (self.root / 'position.json').write_bytes(data)
        self.sample['position_attestation'] = {'path': 'position.json', 'sha256': sha(data)}
        self.sample['literal_text_in_page'] = False
        self.sample['typographic_equivalence'] = {'fixture': True}
        self.item['code'] = self.sample['code'] = 'C2'
        self.item['evidence'][0]['bbox'] = [25, 45, 200, 130]
        self.item['evidence'][1].update(excerpt='C2', bbox=[29, 108, 44, 123])
        bundle = {'sources': [self.source], 'items': [self.item], 'verification': {'samples': [self.sample]}}
        result = inspect_progressive(bundle, [self.source], ('SP',),
                    typographic_sample_reviewer=lambda *_: True,
                    ocr_evidence_reviewer=lambda *_: True,
                    position_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a, position_only=True))
        self.assertTrue(any(e['issue'] == 'sample_position_attestation_invalid' for e in result['errors']))
        self.assertFalse(next(r for r in result['scope_readiness'] if r['stage'] == 'EF')['sampled'])

    def test_explicit_invalid_attestation_never_silently_falls_back(self):
        self.sample['literal_attestation']['sha256'] = '0' * 64
        bundle = {'sources': [self.source], 'items': [self.item], 'verification': {'samples': [self.sample]}}
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: True,
                                     ocr_evidence_reviewer=lambda *_: True,
                                     literal_attestation_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a),
                                     position_reviewer=lambda *_: True)
        self.assertTrue(any(e['issue'] == 'sample_literal_attestation_invalid' for e in result['errors']))
        self.sample.pop('literal_attestation')
        result = inspect_progressive(bundle, [self.source], ('SP',), literal_reviewer=lambda *_: True,
                                     ocr_evidence_reviewer=lambda *_: True,
                                     literal_attestation_reviewer=lambda i, s, a: verify_literal_attestation(self.root, i, s, a),
                                     position_reviewer=lambda *_: True)
        self.assertTrue(next(r for r in result['scope_readiness'] if r['stage'] == 'EF')['sampled'])

    def test_rehashed_fabricated_code_and_component_lack_primary_anchors(self):
        self.item['code'] = self.sample['code'] = self.review['code'] = 'NOT-IN-IMAGE'
        self.item['evidence'][1]['excerpt'] = 'NOT-IN-IMAGE'
        self.review['anchors'][2]['value'] = self.review['anchors'][2]['excerpt'] = 'NOT-IN-IMAGE'
        self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
        self.pin()
        self.assertFalse(self.check())
        # A prefix of the code printed in the crop is not the printed code.
        self.item['code'] = self.sample['code'] = self.review['code'] = 'C'
        self.item['evidence'][1]['excerpt'] = 'C'
        self.review['anchors'][2]['value'] = self.review['anchors'][2]['excerpt'] = 'C'
        self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
        self.pin()
        self.assertFalse(self.check())
        self.item['code'] = self.sample['code'] = self.review['code'] = 'C1'
        self.item['evidence'][1]['excerpt'] = 'C1'
        self.review['anchors'][2]['value'] = self.review['anchors'][2]['excerpt'] = 'C1'
        self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
        self.item['positions'][0]['component'] = self.sample['component'] = self.review['component'] = 'Arte'
        fake_header = 'Ensino Fundamental - Arte'
        self.item['positions'][0]['position_evidence'][0]['excerpt'] = fake_header
        for anchor in self.review['anchors'][:2]:
            anchor['excerpt'] = fake_header
        self.review['anchors'][1]['value'] = 'Arte'
        self.review['positions_sha256'] = sha(canonical(self.item['positions']))
        self.pin()
        self.assertFalse(self.check())

    def test_raster_anchor_requires_independent_crop_specific_review(self):
        path = self.root / 'source.pdf'
        with pymupdf.open(path) as original:
            raster = original[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False).tobytes('png')
        image_pdf = pymupdf.open()
        page = image_pdf.new_page(width=300, height=200)
        page.insert_image(page.rect, stream=raster)
        replacement = self.root / 'raster.pdf'
        image_pdf.save(replacement)
        image_pdf.close()
        replacement.replace(path)
        digest = sha(path.read_bytes())
        self.source['sha256'] = self.sample['artifact_sha256'] = self.review['artifact_sha256'] = digest
        def render(crop):
            with pymupdf.open(path) as pdf:
                pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(crop),
                                        colorspace=pymupdf.csRGB, alpha=False, annots=False)
                return {'method': 'pymupdf-rgb-144dpi-v1', 'width': pix.width, 'height': pix.height,
                        'samples_sha256': sha(pix.samples)}
        self.review['render'] = render(self.review['bbox'])
        for anchor in self.review['anchors']:
            anchor['render'] = render(anchor['bbox'])
        self.scope['artifact_sha256'] = digest
        for entry in self.scope['entries']:
            entry['scope_render'] = render(entry['scope_bbox'])
        self.pin_scope()
        self.pin()
        self.assertFalse(self.check())
        for anchor in self.review['anchors']:
            peer = {'schema': 'curriculos/literal-anchor-review-v1',
                    'method': 'independent-primary-anchor-visual-v1', 'actor_type': 'automated',
                    'actor_id': 'independent-anchor-reviewer', 'reviewed_on': '2026-11-05',
                    'verdict': 'anchor_excerpt_visible_in_original_pdf', 'source_id': 's',
                    'artifact_sha256': digest, 'role': anchor['role'], 'value': anchor['value'],
                    'page': anchor['page'], 'bbox': anchor['bbox'], 'excerpt': anchor['excerpt'],
                    'render_samples_sha256': anchor['render']['samples_sha256']}
            data = canonical(peer)
            name = 'peer-' + anchor['role'] + '.json'
            (self.root / name).write_bytes(data)
            anchor['visual_review'] = {'path': name, 'sha256': sha(data)}
        self.pin()
        self.assertTrue(self.check())
        bad_peer = json.loads((self.root / 'peer-code.json').read_text())
        bad_peer['actor_id'] = self.review['actor_id']
        data = canonical(bad_peer)
        (self.root / 'peer-code.json').write_bytes(data)
        self.review['anchors'][2]['visual_review']['sha256'] = sha(data)
        self.pin()
        self.assertFalse(self.check())

    def test_real_code_and_heading_from_later_rows_do_not_apply_to_item(self):
        path = self.root / 'source.pdf'
        doc = pymupdf.open(path)
        doc[0].insert_text((30, 120), 'C2 outro item')
        doc[0].insert_text((30, 160), 'Arte')
        replacement = self.root / 'expanded.pdf'
        doc.save(replacement)
        doc.close()
        replacement.replace(path)
        digest = sha(path.read_bytes())
        self.source['sha256'] = self.sample['artifact_sha256'] = self.review['artifact_sha256'] = digest
        self.scope['artifact_sha256'] = digest
        def render(crop):
            with pymupdf.open(path) as pdf:
                pix = pdf[0].get_pixmap(matrix=pymupdf.Matrix(2, 2), clip=pymupdf.Rect(crop),
                                        colorspace=pymupdf.csRGB, alpha=False, annots=False)
                return {'method': 'pymupdf-rgb-144dpi-v1', 'width': pix.width, 'height': pix.height,
                        'samples_sha256': sha(pix.samples)}
        def repin_scope():
            self.review['positions_sha256'] = self.scope['positions_sha256'] = sha(canonical(self.item['positions']))
            self.review['evidence_sha256'] = sha(canonical(self.item['evidence']))
            self.review['render'] = render(self.review['bbox'])
            for anchor in self.review['anchors']:
                anchor['render'] = render(anchor['bbox'])
            for entry, anchor in zip(self.scope['entries'], self.review['anchors']):
                entry.update(value=anchor['value'], anchor_bbox=anchor['bbox'],
                             scope_bbox=[20, 10, 250, 180], scope_render=render([20, 10, 250, 180]))
            self.scope['component'] = self.sample['component']
            self.pin_scope()
            self.pin()
        # C2 really exists, but belongs to a different row below this item.
        self.item['code'] = self.sample['code'] = self.review['code'] = 'C2'
        self.item['evidence'][1].update(excerpt='C2', bbox=[29, 108, 44, 123])
        self.review['anchors'][2].update(value='C2', excerpt='C2', bbox=[29, 108, 44, 123])
        self.review['bbox'] = [20, 40, 220, 130]
        repin_scope()
        self.assertFalse(self.check())
        # Arte is a real heading later on the same page, outside this entry.
        self.item['code'] = self.sample['code'] = self.review['code'] = 'C1'
        self.item['evidence'][1].update(excerpt='C1', bbox=[29, 48, 44, 63])
        self.review['anchors'][2].update(value='C1', excerpt='C1', bbox=[29, 48, 44, 63])
        self.review['bbox'] = [20, 40, 220, 80]
        self.item['positions'][0]['component'] = self.sample['component'] = self.review['component'] = 'Arte'
        self.item['positions'][0]['position_evidence'].append(
            {'source_id': 's', 'page': 1, 'bbox': [25, 148, 100, 165], 'excerpt': 'Arte'})
        self.review['anchors'][1].update(value='Arte', excerpt='Arte', bbox=[25, 148, 100, 165])
        repin_scope()
        self.assertFalse(self.check())


if __name__ == '__main__':
    unittest.main()
