import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
import pymupdf
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from progressive_typographic_equivalence import make_typographic_sample_reviewer
from progressive_delivery import inspect_progressive
from test_typographic_span_proof import ProofTest, digest, encoded


class TypographicSampleTest(unittest.TestCase):
    def setUp(self):
        fixture = ProofTest()
        fixture.setUp()
        self.fixture = fixture
        # A small PDF with an explicit component divider, code, same-row
        # vertical year cell and a line-wrap hyphen to adjudicate.
        doc=pymupdf.open(); page=doc.new_page(); page.insert_text((20,25),'CIENCIAS')
        for y in (45,85,130):page.draw_line((50,y),(200,y))
        for x in (50,200):page.draw_line((x,45),(x,130))
        page.insert_text((60,60),'im-'); page.insert_text((60,75),'portancia')
        page.insert_text((120,60),'C'); page.insert_text((120,120),'D'); page.insert_text((35,78),'1o',rotate=90)
        fixture.pdf=doc.tobytes(); doc.close(); fixture.ph=digest(fixture.pdf)
        fixture.side['artifact_sha256']=fixture.ph; fixture.sample['artifact_sha256']=fixture.ph
        fixture.candidate['source_sha256']=fixture.ph; fixture.review['source_sha256']=fixture.ph
        with pymupdf.open(stream=fixture.pdf,filetype='pdf') as doc:
            clip=doc[0].get_text('text',clip=pymupdf.Rect([50,45,200,85]))
        fixture.row['changes'][0]['primary_evidence'][0]['clip_text_sha256']=digest(clip.encode())
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        prior = fixture.sample['samples'][0]
        prior['evidence'][0]['excerpt'] = 'im- portancia'
        prior['evidence'].append({'source_id':'s','page':1,'bbox':[110,48,140,65],
                                  'evidence_role':'code_locator','excerpt':'C'})
        fixture.sample.update(kind='progressive-sample-sidecar-not-publication', source_id='s',
                              publication='base', manifest_sha256='d' * 64)
        fixture.candidate.update(base_publication='base', base_manifest_sha256='d' * 64)
        prior.update(uf='SP', stage='EF', component='Ciencias', page=1,
                     artifact_sha256=fixture.ph, year_stratum=1,
                     position=[{'stage':'EF','component':'Ciencias','years':[1],
                       'position_origin':'explicit_original_same_row_year_cell',
                       'position_evidence':[{'source_id':'s','page':1,'bbox':[20,40,45,85],'excerpt':'1o'}]}])
        sample_bytes = encoded(fixture.sample)
        source_bytes = encoded(fixture.side)
        fixture.candidate['sample_sidecar_sha256'] = digest(sample_bytes)
        fixture.candidate['input_sidecar_sha256'] = digest(source_bytes)
        candidate_bytes = encoded(fixture.candidate)
        fixture.review['candidate_sha256'] = digest(candidate_bytes)
        review_bytes = encoded(fixture.review)
        census={'summary':{'source_id':'s','source_sha256':fixture.ph},'part_extents':{'EF — Ciencias':[1]},
                'organizer_start':{'EF — Ciencias':1},'dividers':[{'kind':'component','part':'EF — Ciencias',
                'page':1,'title':'CIENCIAS','title_lines':[{'bbox':[10,0,140,35],'text':'CIENCIAS'}]}],
                'organizer_rows':[{'page':1,'part':'EF — Ciencias','band':[45,85],'labels':['C']}]}
        blobs = {'pdf': fixture.pdf, 'sample': sample_bytes, 'source_sidecar': source_bytes,
                 'candidate': candidate_bytes, 'review': review_bytes,'component_census':encoded(census)}
        pins = {}
        for name, data in blobs.items():
            path = self.root / (name + ('.pdf' if name == 'pdf' else '.json'))
            path.write_bytes(data)
            pins[name] = {'path': path.name, 'sha256': digest(data)}
        self.source = {'id': 's', 'sha256': fixture.ph, 'local_path': pins['pdf']['path'],
                       'uf': 'SP', 'stages': ['EF'], 'components': ['Ciencias']}
        self.item = {'id': prior['item_id'], 'source_id': 's', 'uf': 'SP', 'code': 'C',
                     'kind': 'habilidade', 'text': fixture.row['proposed_text'], 'positions': copy.deepcopy(prior['position']),
                     'evidence': copy.deepcopy(prior['evidence'])}
        self.sample = {**copy.deepcopy(prior), 'text_sha256': fixture.row['proposed_text_sha256'],
                       'literal_text_in_page': False,
                       'typographic_equivalence': {'version': 'reviewed-line-wrap-spans/1',
                          **{name: pins[name] for name in ('candidate', 'review', 'sample', 'source_sidecar','component_census')}}}

    def tearDown(self):
        self.temp.cleanup()

    def check(self):
        return make_typographic_sample_reviewer(self.root)(self.item, self.source, self.sample)

    def test_reviewed_span_accepts_corrected_item_without_claiming_literal_text(self):
        self.assertTrue(self.check())
        self.sample['literal_text_in_page'] = True
        self.assertFalse(self.check())

    def test_changed_item_or_scope_is_rejected(self):
        for target, field, value in [
            ('item', 'text', 'unreviewed'), ('item', 'code', 'other'),
            ('item', 'evidence', []), ('item', 'positions', []),
            ('sample', 'page', 2), ('sample', 'year_stratum', 3),
            ('sample', 'position', []), ('sample', 'source_id', 'other'),
            ('sample', 'text_sha256', 'a' * 64),
        ]:
            with self.subTest(field=field, target=target):
                obj = self.item if target == 'item' else self.sample
                previous = obj[field]
                obj[field] = value
                self.assertFalse(self.check())
                obj[field] = previous

    def test_tampered_file_or_pin_and_path_escape_are_rejected(self):
        for mutation in ('file', 'pin', 'escape'):
            with self.subTest(mutation=mutation):
                previous = copy.deepcopy(self.sample['typographic_equivalence']['review'])
                path = self.root / previous['path']
                raw = path.read_bytes()
                if mutation == 'file': path.write_bytes(raw + b' ')
                elif mutation == 'pin': self.sample['typographic_equivalence']['review']['sha256'] = '0' * 64
                else: self.sample['typographic_equivalence']['review']['path'] = '../outside.json'
                self.assertFalse(self.check())
                path.write_bytes(raw)
                self.sample['typographic_equivalence']['review'] = previous

    def test_evaluation_cache_does_not_accept_a_proof_changed_after_first_sample(self):
        reviewer=make_typographic_sample_reviewer(self.root)
        self.assertTrue(reviewer(self.item,self.source,self.sample))
        path=self.root/self.sample['typographic_equivalence']['review']['path']
        original=path.read_bytes();path.write_bytes(original+b' ')
        self.assertFalse(reviewer(self.item,self.source,self.sample))
        path.write_bytes(original)
        self.assertTrue(reviewer(self.item,self.source,self.sample))

    def test_generic_false_or_missing_proof_never_passes(self):
        del self.sample['typographic_equivalence']
        self.assertFalse(self.check())

    def test_rehashed_wrong_base_or_sidecar_kind_is_rejected(self):
        for field, value in [('publication', 'wrong-base'), ('kind', 'untrusted-draft')]:
            with self.subTest(field=field):
                # Repin every dependent artifact to isolate the semantic
                # binding, rather than only detecting a stale checksum.
                proof = self.sample['typographic_equivalence']
                original = copy.deepcopy(proof)
                saved = {name: (self.root / proof[name]['path']).read_bytes()
                         for name in ('sample', 'candidate', 'review')}
                prior = json.loads(saved['sample']); prior[field] = value
                prior_bytes = encoded(prior); (self.root / proof['sample']['path']).write_bytes(prior_bytes)
                proof['sample']['sha256'] = digest(prior_bytes)
                candidate = json.loads(saved['candidate']); candidate['sample_sidecar_sha256'] = digest(prior_bytes)
                candidate_bytes = encoded(candidate); (self.root / proof['candidate']['path']).write_bytes(candidate_bytes)
                proof['candidate']['sha256'] = digest(candidate_bytes)
                review = json.loads(saved['review']); review['candidate_sha256'] = digest(candidate_bytes)
                review_bytes = encoded(review); (self.root / proof['review']['path']).write_bytes(review_bytes)
                proof['review']['sha256'] = digest(review_bytes)
                self.assertFalse(self.check())
                for name, data in saved.items(): (self.root / original[name]['path']).write_bytes(data)
                self.sample['typographic_equivalence'] = original

    def test_rehashed_fake_code_or_component_cannot_replace_pdf_evidence(self):
        for mutation in ('code', 'component'):
            with self.subTest(mutation=mutation):
                proof=self.sample['typographic_equivalence']; original=copy.deepcopy(proof)
                saved={name:(self.root/proof[name]['path']).read_bytes()
                       for name in ('sample','candidate','review','source_sidecar','component_census')}
                prior=json.loads(saved['sample']); candidate=json.loads(saved['candidate'])
                review=json.loads(saved['review']); sidecar=json.loads(saved['source_sidecar'])
                census=json.loads(saved['component_census']); old_item=copy.deepcopy(self.item)
                old_sample=copy.deepcopy(self.sample)
                if mutation=='code':
                    self.item['code']='D'; self.sample['code']='D'; prior['samples'][0]['code']='D'
                    candidate['items'][0]['code']='D'; review['items'][0]['code']='D'; sidecar['items'][0]['code']='D'
                    self.item['evidence'][1]['excerpt']='D'; self.sample['evidence'][1]['excerpt']='D'
                    prior['samples'][0]['evidence'][1]['excerpt']='D'
                else:
                    for pos in (self.item['positions'][0],self.sample['position'][0],prior['samples'][0]['position'][0]):pos['component']='Outra'
                    self.sample['component']='Outra'; prior['samples'][0]['component']='Outra'
                    census['part_extents']['EF — Outra']=census['part_extents'].pop('EF — Ciencias')
                    census['organizer_start']['EF — Outra']=census['organizer_start'].pop('EF — Ciencias')
                    census['dividers'][0].update(part='EF — Outra',title='OUTRA')
                for name,value in (('sample',prior),('source_sidecar',sidecar),('component_census',census)):
                    data=encoded(value);(self.root/proof[name]['path']).write_bytes(data);proof[name]['sha256']=digest(data)
                candidate['sample_sidecar_sha256']=proof['sample']['sha256']
                candidate['input_sidecar_sha256']=proof['source_sidecar']['sha256']
                data=encoded(candidate);(self.root/proof['candidate']['path']).write_bytes(data);proof['candidate']['sha256']=digest(data)
                review['candidate_sha256']=proof['candidate']['sha256']
                data=encoded(review);(self.root/proof['review']['path']).write_bytes(data);proof['review']['sha256']=digest(data)
                self.assertFalse(self.check())
                for name,data in saved.items():(self.root/original[name]['path']).write_bytes(data)
                self.item=old_item;self.sample=old_sample

    def test_real_code_from_another_row_in_enlarged_crop_is_rejected(self):
        from typographic_span_proof import verify_typographic_span_package
        proof=self.sample['typographic_equivalence']
        prior=json.loads((self.root/proof['sample']['path']).read_bytes())
        candidate=json.loads((self.root/proof['candidate']['path']).read_bytes())
        review=json.loads((self.root/proof['review']['path']).read_bytes())
        side=json.loads((self.root/proof['source_sidecar']['path']).read_bytes())
        census=json.loads((self.root/proof['component_census']['path']).read_bytes())
        # D is really printed on another line of this PDF. A dishonest broad
        # crop includes it and the reviewed body; both metadata and pins are
        # recomputed, so a simple code-in-crop check would pass.
        self.item['code']='D';self.sample['code']='D';prior['samples'][0]['code']='D'
        candidate['items'][0]['code']='D';review['items'][0]['code']='D';side['items'][0]['code']='D'
        wide=[50,45,200,130];other_code=[110,108,140,125]
        for evidence in (self.item['evidence'],self.sample['evidence'],prior['samples'][0]['evidence']):
            evidence[0]['bbox']=wide;evidence[1]['bbox']=other_code;evidence[1]['excerpt']='D'
        census['organizer_rows'][0]['labels'].append('D')
        # Tamper with both the label and the alleged band and repin it.
        # Only the PDF vector rules reveal the actual row boundary at 85.
        census['organizer_rows'][0]['band']=[45,130]
        with pymupdf.open(stream=self.fixture.pdf,filetype='pdf') as pdf:
            clip=pdf[0].get_text('text',clip=pymupdf.Rect(wide))
        candidate['items'][0]['changes'][0]['primary_evidence'][0].update(bbox=wide,clip_text_sha256=digest(clip.encode()))
        for name,value in (('sample',prior),('source_sidecar',side),('component_census',census)):
            data=encoded(value);(self.root/proof[name]['path']).write_bytes(data);proof[name]['sha256']=digest(data)
        candidate['sample_sidecar_sha256']=proof['sample']['sha256'];candidate['input_sidecar_sha256']=proof['source_sidecar']['sha256']
        data=encoded(candidate);(self.root/proof['candidate']['path']).write_bytes(data);proof['candidate']['sha256']=digest(data)
        review['candidate_sha256']=proof['candidate']['sha256'];data=encoded(review)
        (self.root/proof['review']['path']).write_bytes(data);proof['review']['sha256']=digest(data)
        blobs={k:(self.root/proof[k]['path']).read_bytes() for k in ('candidate','review','sample','source_sidecar')}
        blobs['pdf']=self.fixture.pdf
        verify_typographic_span_package(candidate_bytes=blobs['candidate'],review_bytes=blobs['review'],
          sample_bytes=blobs['sample'],source_sidecar_bytes=blobs['source_sidecar'],pdf_bytes=blobs['pdf'],
          expected_hashes={k:digest(v) for k,v in blobs.items()})
        # Negative control: a forged geometry provider that trusts the wide
        # band makes this exact forgery pass. Real PDF rules must reject it.
        with patch('progressive_typographic_equivalence._vector_cell',return_value=wide):
            self.assertTrue(self.check())
        self.assertFalse(self.check())

    def test_duplicate_census_row_fails_closed(self):
        proof=self.sample['typographic_equivalence']; path=self.root/proof['component_census']['path']
        original=json.loads(path.read_bytes())
        original['organizer_rows'].append(copy.deepcopy(original['organizer_rows'][0]))
        data=encoded(original);path.write_bytes(data);proof['component_census']['sha256']=digest(data)
        self.assertFalse(self.check())

    def test_real_reviewer_is_used_by_progressive_inspector(self):
        bundle = {'sources': [self.source], 'items': [self.item], 'coverage': [],
                  'verification': {'samples': [self.sample]}}
        missing_position = inspect_progressive(bundle, [self.source], required_ufs=('SP',),
                    typographic_sample_reviewer=make_typographic_sample_reviewer(self.root))
        self.assertTrue(any(error['issue'] == 'sample_position_unverified' for error in missing_position['errors']))
        evaluate = lambda: inspect_progressive(bundle, [self.source], required_ufs=('SP',),
                    typographic_sample_reviewer=make_typographic_sample_reviewer(self.root),
                    position_reviewer=lambda *_: True)
        report = evaluate()
        self.assertFalse(any(error['issue'] == 'sample_literal_failure' for error in report['errors']))
        self.assertEqual(report['sample_revalidations'][0]['method'], 'reviewed-typographic-span-equivalence')
        self.sample['typographic_equivalence']['review']['sha256'] = '0' * 64
        self.assertTrue(any(error['issue'] in ('sample_literal_failure','sample_position_unverified') for error in evaluate()['errors']))

    def test_claiming_literal_cannot_skip_declared_typographic_proof(self):
        self.sample['literal_text_in_page'] = True
        bundle = {'sources': [self.source], 'items': [self.item], 'coverage': [],
                  'verification': {'samples': [self.sample]}}
        report = inspect_progressive(bundle, [self.source], required_ufs=('SP',),
                   typographic_sample_reviewer=make_typographic_sample_reviewer(self.root))
        self.assertTrue(any(error['issue'] == 'sample_typographic_literal_conflict' for error in report['errors']))
        # A pinned hash alone cannot turn corrected, non-literal text into a
        # literal sample. The reported conflict survives a missing reviewer.
        report = inspect_progressive(bundle, [self.source], required_ufs=('SP',))
        self.assertTrue(any(error['issue'] == 'sample_typographic_literal_conflict' for error in report['errors']))


if __name__ == '__main__':
    unittest.main()
