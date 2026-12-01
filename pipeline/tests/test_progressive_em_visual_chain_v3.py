"""Pure synthetic tests for the detached MAT visual evidence chain /3.

These tests exercise JSON/filesystem pins and valid synthetic RGB PNG bytes.
They do not open source PDFs, invoke Composer, or run a gate; the synthetic
images do not establish source-image visual review.
"""
import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import progressive_em_canonical as canonical
from progressive_em_canonical import (
    COMBINED_PORTABILITY_SCHEMA, COMBINED_PORTABILITY_SCHEMA_V3,
    MAT_P195_ADDENDUM_PROOF_SCHEMA_V3, MAT_VISUAL_REVIEW_PROOF_SCHEMA_V3,
    MAT_VISUAL_RENDER_BATCH_SCHEMA_V2, MAT_VISUAL_REVIEW_PAGES,
    _validate_png_rgb8, _validate_visual_review_chain_v3, digest_object,
)


class VisualChainV3(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.old_profile_sha = canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256
        self.old_run_id = canonical.MAT_VISUAL_RENDER_RUN_ID
        self.run_id = 'synthetic-render-run'
        canonical.MAT_VISUAL_RENDER_RUN_ID = self.run_id
        self.run_prefix = f'var/jobs/{self.run_id}/'
        self.timestamp = '2026-11-19T12:00:00+00:00'
        self.source = {'id': 'rs-source', 'sha256': 'a' * 64, 'uf': 'RS',
                       'stages': ['EM'], 'bytes': 2048,
                       'local_path': 'protected.pdf', 'pages': 287}
        self.reviewer = '/root/ac_dep'
        page_sizes = (6, 9, 9, 9, 10)
        self.items = []
        self.occurrences = []
        ordinal = 1
        for page, count in zip(MAT_VISUAL_REVIEW_PAGES, page_sizes):
            for _ in range(count):
                code = f'EM13MAT{ordinal:03d}'
                item_id = f'rs-{ordinal:03d}'
                self.items.append({'id': item_id, 'source_id': self.source['id'],
                    'code': code, 'evidence': [{'source_id': self.source['id'], 'page': page}]})
                literal = code + '?' if page == 195 and ordinal == 43 else '(' + code + ')'
                self.occurrences.append({'page': page, 'normalized_catalog_code': code,
                    'literal_code_as_seen': literal,
                    'text_as_visually_read': f'Synthetic text for {code}',
                    'review_status': ('statement_legible_code_prefix_not_printed'
                        if literal.endswith('?') else 'visual_code_and_statement_match'),
                    'note': 'synthetic fixture'})
                ordinal += 1
        self.item_ids = [row['id'] for row in self.items]
        self.census = {'artifact_sha256': self.source['sha256'],
            'units': [{'item_ids': self.item_ids}]}
        self.renders = []
        self.render_bytes = {}
        for page in MAT_VISUAL_REVIEW_PAGES:
            raw = self._png_rgb(100, 100, bytes((page % 256, 20, 30)) * 10_000,
                                x_ppm=7087, y_ppm=7087)
            ref = self._write(self.run_prefix + f'renders-180dpi/page-{page}.png', raw)
            self.renders.append({'page': page, **ref})
            self.render_bytes[page] = raw
        report = self._write('visual/review.md', b'Synthetic review report; not a visual review.')
        image_rows = [{'page': item['page'], 'path': item['path'],
                       'sha256': item['sha256'], 'bytes': len(self.render_bytes[item['page']])}
                      for item in self.renders]
        review = {'schema': 'curriculos/rs-mat-independent-visual-review/1',
            'status': 'reviewed_visual_with_one_literal_code_ambiguity',
            'reviewer_identity': self.reviewer,
            'method': 'Comparison aid: census supplied; synthetic fixture only.',
            'source': {'source_id': self.source['id'], 'edition': 'synthetic',
                'protected_path': 'protected.pdf', 'working_copy_path': 'work.pdf',
                'sha256': self.source['sha256']},
            'images': image_rows,
            'heading': {'page': 191, 'title': 'Synthetic',
                'column': 'Habilidades da BNCC para a Área de Matemática e suas Tecnologias.'},
            'counts_by_page': {'191': 6, '192': 9, '193': 9, '194': 9, '195': 10},
            'occurrences': self.occurrences, 'ambiguities': [],
            'limits': ['Synthetic test data; not evidence of source pixels.']}
        review_pin = self._write('visual/review.json', json.dumps(review).encode())
        self._make_v2_render_chain()
        self.visual_ref = self._write('visual/proof.json', b'visual wrapper placeholder')
        self.visual = {'schema': MAT_VISUAL_REVIEW_PROOF_SCHEMA_V3,
            'source_sha256': self.source['sha256'],
            'item_ids_sha256': digest_object(sorted(self.item_ids)), 'record_count': 43,
            'independent_of_extraction': True, 'reviewer': self.reviewer,
            'pages': list(MAT_VISUAL_REVIEW_PAGES), 'review_mode': 'assisted_not_blind',
            'source_documents': {'report': report, 'review_json': review_pin,
                                 'page_renders': self.renders,
                                 'render_provenance': self.render_proof_ref}}
        reread = self._write('visual/p195-reread.md',
            (self.occurrences[-1]['literal_code_as_seen'] + ' -> (' +
             self.occurrences[-1]['normalized_catalog_code'] + ')').encode())
        self.addendum = {'schema': MAT_P195_ADDENDUM_PROOF_SCHEMA_V3,
            'source_sha256': self.source['sha256'],
            'item_ids_sha256': digest_object(sorted(self.item_ids)), 'record_count': 43,
            'independent_of_extraction': True, 'reviewer': self.reviewer, 'page': 195,
            'visual_review_proof_sha256': self.visual_ref['sha256'],
            'visual_review_report_sha256': report['sha256'],
            'visual_review_json_sha256': review_pin['sha256'], 'reread_report': reread,
            'p195_render': self.renders[-1],
            'correction': {'initial_literal_code': self.occurrences[-1]['literal_code_as_seen'],
                'reread_literal_code': '(' + self.occurrences[-1]['normalized_catalog_code'] + ')',
                'scope': 'code_marker_only'}}

    def tearDown(self):
        canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256 = self.old_profile_sha
        canonical.MAT_VISUAL_RENDER_RUN_ID = self.old_run_id
        self.temp.cleanup()

    def _write(self, relative, raw):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        return {'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()}

    def _write_json(self, relative, value):
        return self._write(relative, json.dumps(value, ensure_ascii=False, sort_keys=True,
            separators=(',', ':')).encode())

    def _make_v2_render_chain(self, *, ledger_state='work_copy_ready',
                              ledger_started_at=None, ledger_finished_at=None,
                              approved_profile=False):
        manifest_ref = self._write_json('inputs/source-manifest.json', {
            'id': 'synthetic-base', 'sources': [self.source]})
        source_work_path = 'var/jobs/source-work/source-work.pdf'
        ledger_path = 'var/jobs/source-work/retention.json'
        ledger_ref_raw = self._write_json(ledger_path, {
            'schema': 'curriculos/source-pdf-work/1', 'run_id': 'source-work',
            'state': ledger_state, 'purpose': 'review', 'owner': 123,
            'manifest': manifest_ref['path'], 'manifest_sha256': manifest_ref['sha256'],
            'source_id': self.source['id'], 'source_sha256': self.source['sha256'],
            'declared_pdf': self.source['local_path'], 'input_pdf': 'protected.pdf',
            'protected_pdf': f"var/source-pdfs/{self.source['sha256']}/source.pdf",
            'work_pdf': source_work_path, 'started_at': ledger_started_at or self.timestamp,
            'finished_at': ledger_finished_at or self.timestamp, 'pdf_peak_additional_bytes': 2048,
            'retention': 'preserve protected PDF; review work file at end of job'})
        manifest_full = {**manifest_ref, 'publication': 'synthetic-base'}
        ledger_ref = {**ledger_ref_raw, 'run_id': 'source-work', 'uid': 123}
        self.workcopy_ref = self._write_json('var/jobs/source-work/source-workcopy-proof.json', {
            'schema': 'curriculos/source-pdf-workcopy-proof/1',
            'manifest': manifest_full,
            'source': {'id': self.source['id'], 'uf': 'RS', 'stages': ['EM'],
                'sha256': self.source['sha256'], 'bytes': 2048, 'page_count': 287,
                'declared_local_path': 'protected.pdf'},
            'workcopy': {'path': source_work_path, 'sha256': self.source['sha256'],
                'bytes': 2048, 'dev': 11, 'ino': 22, 'uid': 123, 'nlink': 1},
            'workspace_ledger': ledger_ref,
            'owner': {'owner_actor_id': 'synthetic-owner', 'owner_uid': 123},
            'runtime': {'python_implementation': 'cpython', 'python_version': '3.11.15',
                'pymupdf_version': '1.26.7', 'module_sha256': {
                    path: 'd' * 64 for path in ('pipeline/source_pdf_workspace.py',
                    'pipeline/progressive_em_workcopy.py', 'pipeline/progressive_em_canonical.py',
                    'pipeline/progressive_census.py', 'pipeline/progressive_delivery.py',
                    'pipeline/release_check.py')}},
            'anchor_policy': {'physical_pages': [191, 192, 193, 194, 195],
                              'normalizer': 'whitespace-slash-casefold-v1'}})

        project_root = Path(__file__).resolve().parents[2]
        if approved_profile:
            executor_raw = (project_root / canonical.MAT_VISUAL_RENDER_EXECUTOR_PATH).read_bytes()
            profile_raw = (project_root / canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH).read_bytes()
            profile = json.loads(profile_raw)
        else:
            executor_raw = b'# synthetic fixed executor fixture; not executed'
            profile_raw = None
            profile = None
        executor_sha = hashlib.sha256(executor_raw).hexdigest()
        self._write(canonical.MAT_VISUAL_RENDER_EXECUTOR_PATH, executor_raw)
        canonical_ref = self._write('pipeline/progressive_em_canonical.py',
                                    Path(canonical.__file__).read_bytes())
        if not approved_profile:
            profile = {'schema': 'curriculos/rs-mat-render-admission/1',
                'profile_id': 'rs-mat-180dpi-v1',
                'executor_path': canonical.MAT_VISUAL_RENDER_EXECUTOR_PATH,
                'executor_sha256': executor_sha,
                'runtime': {'python_implementation': 'cpython', 'python_version': '3.11.15',
                            'pymupdf_version': '1.26.7'},
                'dpi': 180, 'colorspace': 'RGB', 'alpha': False,
                'pages': list(MAT_VISUAL_REVIEW_PAGES), 'matrix': [2.5, 0, 0, 2.5, 0, 0]}
            profile_raw = json.dumps(profile, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()
        profile_ref = self._write(canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH, profile_raw)
        canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256 = profile_ref['sha256']

        proof_source = {'source_id': self.source['id'],
            'protected_sha256': self.source['sha256'], 'workcopy_path': source_work_path,
            'workcopy_sha256': self.source['sha256'], 'page_count': 287}
        options = {'dpi': 180, 'colorspace': 'RGB', 'alpha': False,
            'matrix': [2.5, 0, 0, 2.5, 0, 0],
            'matrix_derivation': 'uniform scale dpi/72 on x and y; zero shear and translation'}
        outputs = []
        for render in self.renders:
            outputs.append({'page': render['page'], 'path': render['path'],
                'sha256': render['sha256'], 'bytes': len(self.render_bytes[render['page']]),
                'width': 100, 'height': 100, 'rotation': 0,
                'page_rect_points': [0.0, 0.0, 40.0, 40.0],
                'matrix': [2.5, 0, 0, 2.5, 0, 0],
                'pHYs': {'x_ppm': 7087, 'y_ppm': 7087, 'unit': 'meter'}})
        budget = {'minimum_free_bytes': 20 * 1024 ** 3 + 1024 * 1024 + 32 * 1024 ** 2,
            'estimated_peak_additional_bytes': 1024 * 1024,
            'max_output_bytes': 32 * 1024 ** 2, 'max_workers': 1}
        owner = {'actor_route': '/test/synthetic', 'uid': 123}
        resources = {'run_directory': f'var/jobs/{self.run_id}',
            'registration': self.run_prefix + 'registration.json',
            'retention': self.run_prefix + 'retention.json',
            'operation_entry': self.run_prefix + 'operation-entry.json',
            'event_journal': self.run_prefix + 'render-events.jsonl',
            'inventory_before': self.run_prefix + 'inventory-before.json',
            'inventory_after': self.run_prefix + 'inventory-after.json',
            'output_directory': self.run_prefix + 'renders-180dpi',
            'render_proof': self.run_prefix + 'render-provenance.json'}
        inputs = {'manifest': {'path': manifest_ref['path'], 'sha256': manifest_ref['sha256']},
            'source_workcopy_proof': self.workcopy_ref, 'workcopy_ledger': ledger_ref,
            'admission_profile': profile_ref,
            'executor': {'path': profile['executor_path'], 'sha256': executor_sha},
            'canonical_code': canonical_ref}
        planned_paths = {'operation_entry': resources['operation_entry'],
            'event_journal': resources['event_journal'],
            'inventory_before': resources['inventory_before'],
            'inventory_after': resources['inventory_after'],
            'render_proof': resources['render_proof'],
            'outputs': [row['path'] for row in outputs]}
        registration = {'schema': 'curriculos/rs-mat-render-retention/2',
            'run_id': self.run_id, 'owner': owner,
            'purpose': 'Render only pinned RS MAT physical pages 191–195 for independent visual review.',
            'started_at': self.timestamp, 'updated_at': self.timestamp,
            'state': 'admitting', 'inputs': inputs,
            'planned_paths': planned_paths, 'budget': budget}
        registration_ref = self._write_json(resources['registration'], registration)
        entry = {'schema': 'curriculos/rs-mat-render-operation-entry/1',
            'run_id': self.run_id, 'owner': owner,
            'manifest': inputs['manifest'], 'source_workcopy_proof': self.workcopy_ref,
            'workcopy_ledger': ledger_ref, 'source': proof_source,
            'canonical_code': canonical_ref,
            'admission_profile': profile_ref,
            'executor': inputs['executor'], 'runtime': profile['runtime'],
            'pages': list(MAT_VISUAL_REVIEW_PAGES), 'render_options': options,
            'resources': resources, 'budget': budget, 'registered_at': self.timestamp}
        entry_ref = self._write_json(resources['operation_entry'], entry)
        inventory_refs = {}
        free_bytes = budget['minimum_free_bytes'] + budget['estimated_peak_additional_bytes'] + budget['max_output_bytes']
        for name in ('inventory_before', 'inventory_after'):
            inventory_refs[name] = self._write_json(resources[name], {
                'disk': {'passed': True, 'available_bytes': free_bytes},
                'processes': {'ok': True}, 'mounts': {'ok': True},
                'docker_disk': {'ok': True}, 'docker_inventory': {'ok': True},
                'var_subdirectories': {'ok': True}})

        lock_identity = {'dev': 2, 'ino': 3, 'uid': 123, 'gid': 123,
                         'mode': 0o100600, 'nlink': 1}
        process = {'host': 'synthetic-host', 'pid': 1234, 'start': self.timestamp}
        fd = self.workcopy_ref
        workcopy = json.loads((self.root / self.workcopy_ref['path']).read_bytes())
        copy = workcopy['workcopy']
        events = [
            {'kind': 'retention-registered', 'at': self.timestamp,
             'registration_path': registration_ref['path'],
             'registration_sha256': registration_ref['sha256']},
            {'kind': 'operation-entry-registered', 'at': self.timestamp,
             'operation_entry_path': entry_ref['path'], 'operation_entry_sha256': entry_ref['sha256']},
            {'kind': 'lock-acquired', 'at': self.timestamp,
             'lock_path': 'var/jobs/.rs-source-replacement.workspace.lock',
             'lock_identity': lock_identity, 'process': process},
            {'kind': 'consumer-code-verified', 'at': self.timestamp,
             'path': canonical_ref['path'], 'sha256': canonical_ref['sha256']},
            {'kind': 'inventory-before-recorded', 'at': self.timestamp,
             'inventory': inventory_refs['inventory_before'], 'free_bytes': free_bytes},
            {'kind': 'workcopy-fd-opened', 'at': self.timestamp,
             'path': copy['path'], 'dev': copy['dev'], 'ino': copy['ino'],
             'uid': copy['uid'], 'nlink': copy['nlink'], 'bytes': copy['bytes']},
            {'kind': 'workcopy-fd-verified', 'at': self.timestamp,
             'sha256': self.source['sha256'], 'bytes': copy['bytes'], 'dev': copy['dev'],
             'ino': copy['ino'], 'uid': copy['uid'], 'nlink': copy['nlink']},
            {'kind': 'runtime-verified', 'at': self.timestamp, 'runtime': profile['runtime']},
            {'kind': 'document-opened', 'at': self.timestamp,
             'page_count': 287, 'source_sha256': self.source['sha256']},
        ]
        for output in outputs:
            events.append({'kind': 'page-rendered', 'at': self.timestamp, **output})
        events.extend([
            {'kind': 'workcopy-fd-reverified', 'at': self.timestamp,
             'sha256': self.source['sha256'], 'bytes': copy['bytes'], 'dev': copy['dev'],
             'ino': copy['ino'], 'mtime_ns': 100},
            {'kind': 'inventory-after-recorded', 'at': self.timestamp,
             'inventory': inventory_refs['inventory_after'], 'free_bytes': free_bytes},
            {'kind': 'lock-released', 'at': self.timestamp,
             'lock_path': 'var/jobs/.rs-source-replacement.workspace.lock',
             'lock_identity': lock_identity, 'process': process},
            {'kind': 'completed', 'at': self.timestamp, 'outputs': outputs,
             'total_output_bytes': sum(row['bytes'] for row in outputs),
             'workcopy_sha256_after': self.source['sha256'],
             'retention_final_state': 'completed_retained'}])
        journal_rows = []
        previous = None
        for sequence, event in enumerate(events, start=1):
            body = {'sequence': sequence, 'previous_event_sha256': previous, 'event': event}
            event_sha = hashlib.sha256(json.dumps(body, sort_keys=True,
                separators=(',', ':')).encode()).hexdigest()
            journal_rows.append({**body, 'event_sha256': event_sha})
            previous = event_sha
        journal_raw = b''.join(json.dumps(row, sort_keys=True, separators=(',', ':')).encode() + b'\n'
                               for row in journal_rows)
        journal_ref = self._write(resources['event_journal'], journal_raw)
        retention = {'schema': 'curriculos/rs-mat-render-retention/2',
            'run_id': self.run_id, 'owner': owner, 'purpose': registration['purpose'],
            'started_at': self.timestamp, 'updated_at': self.timestamp,
            'state': 'completed_retained', 'inputs': inputs,
            'registration': registration_ref, 'operation_entry': entry_ref,
            'event_journal': journal_ref, 'inventory_before': inventory_refs['inventory_before'],
            'inventory_after': inventory_refs['inventory_after'],
            'output_paths': [row['path'] for row in outputs],
            'terminal_event_sha256': journal_rows[-1]['event_sha256'], 'budget': budget}
        retention_ref = self._write_json(resources['retention'], retention)
        render_proof = {'schema': MAT_VISUAL_RENDER_BATCH_SCHEMA_V2, 'status': 'completed',
            'operation_entry': entry_ref, 'retention': retention_ref,
            'event_journal': journal_ref, 'executor_approval': profile_ref,
            'source_workcopy_proof': self.workcopy_ref,
            'source': proof_source,
            'renderer': {'name': 'PyMuPDF', 'version': '1.26.7',
                'python_implementation': 'cpython', 'python_version': '3.11.15',
                'renderer_code': inputs['executor'], 'dpi': 180, 'colorspace': 'RGB',
                'alpha': False},
            'options': options, 'outputs': outputs}
        self.render_proof_ref = self._write_json(resources['render_proof'], render_proof)

    @staticmethod
    def _png_rgb(width, height, pixel_bytes, *, x_ppm=None, y_ppm=None):
        def chunk(kind, data):
            return (struct.pack('>I', len(data)) + kind + data +
                    struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
        scanlines = b''.join(b'\x00' + pixel_bytes[row * width * 3:(row + 1) * width * 3]
                             for row in range(height))
        phys = chunk(b'pHYs', struct.pack('>IIB', x_ppm, y_ppm, 1)) if x_ppm is not None else b''
        return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) + phys +
            chunk(b'IDAT', zlib.compress(scanlines)) + chunk(b'IEND', b''))

    def _validate(self, visual=None, addendum=None):
        return _validate_visual_review_chain_v3(self.root, self.source, self.census,
            self.items, self.item_ids, visual or self.visual,
            addendum or self.addendum, self.visual_ref, self.workcopy_ref)

    def test_accepts_closed_direct_pin_chain_and_discloses_assisted_review(self):
        result = self._validate()
        self.assertEqual(result['review_mode'], 'assisted_not_blind')
        self.assertEqual(result['reviewer'], self.reviewer)

    def test_rejects_open_keysets_and_retention_only_or_missing_documents(self):
        extra = json.loads(json.dumps(self.visual)); extra['arbitrary'] = True
        with self.assertRaisesRegex(ValueError, 'keyset'):
            self._validate(visual=extra)
        no_docs = json.loads(json.dumps(self.visual)); no_docs['source_documents'] = {}
        with self.assertRaisesRegex(ValueError, 'source_documents'):
            self._validate(visual=no_docs)

    def test_rejects_changed_render_bytes(self):
        page_path = self.root / self.renders[0]['path']
        page_path.write_bytes(page_path.read_bytes() + b'changed')
        with self.assertRaisesRegex(ValueError, 'bytes or identity'):
            self._validate()

    def test_rejects_signature_only_and_corrupt_png_streams(self):
        valid = self._png_rgb(3, 2, bytes((10, 20, 30)) * 6)
        for raw in (b'\x89PNG\r\n\x1a\nnot-an-image', valid[:-8]):
            with self.subTest(tail=raw[-12:]), self.assertRaises(ValueError):
                _validate_png_rgb8(raw, 'synthetic-negative')

    def test_rejects_incomplete_review_statuses(self):
        ref = self.visual['source_documents']['review_json']
        path = self.root / ref['path']
        review = json.loads(path.read_bytes())
        review['status'] = 'synthetic_fixture'
        raw = json.dumps(review).encode(); path.write_bytes(raw)
        visual = json.loads(json.dumps(self.visual))
        visual['source_documents']['review_json']['sha256'] = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, 'provenance or non-blind'):
            self._validate(visual=visual)

        review['status'] = 'reviewed_visual_with_one_literal_code_ambiguity'
        review['occurrences'][0]['review_status'] = 'pending'
        raw = json.dumps(review).encode(); path.write_bytes(raw)
        visual['source_documents']['review_json']['sha256'] = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, 'invalid typed fields'):
            self._validate(visual=visual)

    def test_rejects_render_provenance_not_bound_to_workcopy(self):
        ref = self.visual['source_documents']['render_provenance']
        path = self.root / ref['path']
        original = path.read_bytes()
        proof = json.loads(original)
        proof['source']['workcopy_sha256'] = 'c' * 64
        raw = json.dumps(proof).encode(); path.write_bytes(raw)
        visual = json.loads(json.dumps(self.visual))
        visual['source_documents']['render_provenance']['sha256'] = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, 'does not bind the exact pinned source workcopy'):
            self._validate(visual=visual)

        proof = json.loads(original); proof['outputs'][0]['page'] = 192
        raw = json.dumps(proof).encode(); path.write_bytes(raw)
        visual['source_documents']['render_provenance']['sha256'] = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, 'output differs from directly pinned PNG bytes'):
            self._validate(visual=visual)

    def test_rejects_legacy_or_open_render_receipts_without_fallback(self):
        ref = self.visual['source_documents']['render_provenance']
        proof = json.loads((self.root / ref['path']).read_bytes())
        proof['schema'] = 'curriculos/rs-mat-page-render-batch/1'
        changed = self._write_json(ref['path'], proof)
        visual = json.loads(json.dumps(self.visual))
        visual['source_documents']['render_provenance'] = changed
        with self.assertRaisesRegex(ValueError, 'Malformed or incomplete render batch v2'):
            self._validate(visual=visual)

        proof['schema'] = MAT_VISUAL_RENDER_BATCH_SCHEMA_V2
        proof['unreviewed'] = True
        changed = self._write_json(ref['path'], proof)
        visual['source_documents']['render_provenance'] = changed
        with self.assertRaisesRegex(ValueError, 'Malformed or incomplete render batch v2'):
            self._validate(visual=visual)

    def test_refuses_v2_when_independent_profile_pin_is_not_frozen(self):
        canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_SHA256 = ''
        with self.assertRaisesRegex(ValueError, 'profile SHA is not frozen'):
            self._validate()

    def test_binds_to_fixed_approved_profile_and_runner_bytes(self):
        self._make_v2_render_chain(approved_profile=True)
        self.visual['source_documents']['render_provenance'] = self.render_proof_ref
        result = self._validate()
        self.assertEqual(result['reviewer'], self.reviewer)
        profile = json.loads((self.root / canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH).read_bytes())
        proof = json.loads((self.root / self.render_proof_ref['path']).read_bytes())
        self.assertEqual(proof['executor_approval']['sha256'],
            '0e4af46a44195cb8dffb5c538f07435f1949909ba26628791bc3a967257c8a3c')
        self.assertEqual(profile['executor_sha256'],
            '917bfa114682c45bd41c288ef42807a15679755e3509222b25bf4603875c33b2')
        self.assertEqual(proof['renderer']['renderer_code']['sha256'], profile['executor_sha256'])

    def test_rejects_run_id_escape_and_retention_time_reversal(self):
        proof_ref = self.visual['source_documents']['render_provenance']
        proof = json.loads((self.root / proof_ref['path']).read_bytes())
        other_path = 'var/jobs/forged-run/render-provenance.json'
        changed_ref = self._write_json(other_path, proof)
        visual = json.loads(json.dumps(self.visual))
        visual['source_documents']['render_provenance'] = changed_ref
        with self.assertRaisesRegex(ValueError, 'canonical var/jobs'):
            self._validate(visual=visual)

        retention = json.loads((self.root / proof['retention']['path']).read_bytes())
        retention['updated_at'] = '2026-11-19T11:00:00+00:00'
        retention_ref = self._write_json(proof['retention']['path'], retention)
        proof['retention'] = retention_ref
        changed_ref = self._write_json(proof_ref['path'], proof)
        visual['source_documents']['render_provenance'] = changed_ref
        with self.assertRaisesRegex(ValueError, 'timestamps are not monotonic'):
            self._validate(visual=visual)

    def test_rejects_source_ledger_not_ready_before_render(self):
        self._make_v2_render_chain(ledger_finished_at='2026-11-19T12:01:00+00:00')
        self.visual['source_documents']['render_provenance'] = self.render_proof_ref
        with self.assertRaisesRegex(ValueError, 'not ready before the render operation'):
            self._validate()

        self._make_v2_render_chain(ledger_state='running')
        self.visual['source_documents']['render_provenance'] = self.render_proof_ref
        with self.assertRaisesRegex(ValueError, 'does not bind its proof/source/manifest'):
            self._validate()

    def test_rejects_invalid_or_reversed_source_ledger_timestamps(self):
        self._make_v2_render_chain(ledger_started_at='2026-11-19T12:02:00+00:00',
                                   ledger_finished_at='2026-11-19T12:01:00+00:00')
        self.visual['source_documents']['render_provenance'] = self.render_proof_ref
        with self.assertRaisesRegex(ValueError, 'not ready before the render operation'):
            self._validate()

        self._make_v2_render_chain(ledger_started_at='2026-11-19T11:59:00',
                                   ledger_finished_at=self.timestamp)
        self.visual['source_documents']['render_provenance'] = self.render_proof_ref
        with self.assertRaisesRegex(ValueError, 'must include a timezone'):
            self._validate()

    def test_rejects_unapproved_executor_and_changed_admission_profile(self):
        ref = self.visual['source_documents']['render_provenance']
        original = json.loads((self.root / ref['path']).read_bytes())
        executor = self.root / canonical.MAT_VISUAL_RENDER_EXECUTOR_PATH
        executor.write_bytes(b'# changed after approval')
        with self.assertRaisesRegex(ValueError, 'executor bytes differ'):
            self._validate()

        executor.write_bytes(b'# synthetic fixed executor fixture; not executed')
        profile_path = self.root / canonical.MAT_VISUAL_RENDER_ADMISSION_PROFILE_PATH
        profile = json.loads(profile_path.read_bytes())
        profile['runtime']['python_version'] = '3.11.999'
        profile_path.write_text(json.dumps(profile), encoding='utf8')
        with self.assertRaisesRegex(ValueError, 'bytes or identity differ'):
            self._validate()

    def test_rejects_consumer_source_drift_after_operation_entry(self):
        consumer = self.root / 'pipeline/progressive_em_canonical.py'
        consumer.write_bytes(consumer.read_bytes() + b'\n# changed')
        with self.assertRaisesRegex(ValueError, 'current canonical consumer bytes'):
            self._validate()

    def test_rejects_hash_rechained_receipt_with_journal_payload_tampering(self):
        visual = json.loads(json.dumps(self.visual))
        proof_ref = visual['source_documents']['render_provenance']
        proof = json.loads((self.root / proof_ref['path']).read_bytes())
        journal_ref = proof['event_journal']
        journal_path = self.root / journal_ref['path']
        rows = [json.loads(line) for line in journal_path.read_text().splitlines()]
        rows[5]['event']['bytes'] += 1
        raw_journal = b''.join(json.dumps(row, sort_keys=True, separators=(',', ':')).encode() + b'\n'
                               for row in rows)
        journal_path.write_bytes(raw_journal)
        journal_ref = {'path': journal_ref['path'],
                       'sha256': hashlib.sha256(raw_journal).hexdigest()}
        retention_path = self.root / proof['retention']['path']
        retention = json.loads(retention_path.read_bytes())
        retention['event_journal'] = journal_ref
        retention_ref = self._write_json(proof['retention']['path'], retention)
        proof['event_journal'] = journal_ref
        proof['retention'] = retention_ref
        proof_ref = self._write_json(proof_ref['path'], proof)
        visual['source_documents']['render_provenance'] = proof_ref
        with self.assertRaisesRegex(ValueError, 'sequence or hash chain'):
            self._validate(visual=visual)

    def test_rejects_render_geometry_or_density_that_disagrees_with_png(self):
        ref = self.visual['source_documents']['render_provenance']
        proof = json.loads((self.root / ref['path']).read_bytes())
        proof['outputs'][0]['page_rect_points'] = [0, 0, 41, 40]
        changed = self._write_json(ref['path'], proof)
        visual = json.loads(json.dumps(self.visual))
        visual['source_documents']['render_provenance'] = changed
        with self.assertRaisesRegex(ValueError, 'dimensions are inconsistent'):
            self._validate(visual=visual)

        proof['outputs'][0]['page_rect_points'] = [0, 0, 40, 40]
        proof['outputs'][0]['pHYs'] = {'x_ppm': 1, 'y_ppm': 1, 'unit': 'meter'}
        changed = self._write_json(ref['path'], proof)
        visual['source_documents']['render_provenance'] = changed
        with self.assertRaisesRegex(ValueError, 'output differs from directly pinned PNG bytes'):
            self._validate(visual=visual)

    def test_rejects_occurrence_mapping_even_when_review_json_is_rehashed(self):
        ref = self.visual['source_documents']['review_json']
        path = self.root / ref['path']
        review = json.loads(path.read_bytes())
        review['occurrences'][0]['page'] = 192
        raw = json.dumps(review).encode(); path.write_bytes(raw)
        altered = json.loads(json.dumps(self.visual))
        altered['source_documents']['review_json']['sha256'] = hashlib.sha256(raw).hexdigest()
        with self.assertRaisesRegex(ValueError, 'code/page rows'):
            self._validate(visual=altered)

    def test_addendum_direct_pins_reviewer_and_scope_are_closed(self):
        bad = json.loads(json.dumps(self.addendum)); bad['reviewer'] = '/root/other'
        with self.assertRaisesRegex(ValueError, 'addendum does not bind'):
            self._validate(addendum=bad)
        bad = json.loads(json.dumps(self.addendum)); bad['correction']['scope'] = 'full-text'
        with self.assertRaisesRegex(ValueError, 'correction must resolve only'):
            self._validate(addendum=bad)

    def test_schema_versions_are_distinct_and_v2_is_historical(self):
        self.assertNotEqual(COMBINED_PORTABILITY_SCHEMA, COMBINED_PORTABILITY_SCHEMA_V3)
        self.assertEqual(COMBINED_PORTABILITY_SCHEMA,
            'curriculos/progressive-em-canonical-combined-census-successor/2')


if __name__ == '__main__':
    unittest.main()
