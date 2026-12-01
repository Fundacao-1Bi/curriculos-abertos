import sys
import unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from position_evidence import verify_vertical_year_position


class Page:
    def __init__(self): self.text = '1º E 2º'; self.direction = (0., -1.)
    def get_text(self, kind, clip=None):
        return {'blocks': [{'lines': [{'dir': self.direction, 'spans': [{'text': self.text}]}]}]}


class PositionEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.page = Page(); self.document = [self.page]
        self.item = {'source_id':'s', 'evidence':[{'source_id':'s','page':1,'bbox':[20,10,100,40]}]}
        self.position = {'position_origin':'explicit_original_same_row_year_cell','years':[1,2],
                         'position_evidence':[{'source_id':'s','page':1,'bbox':[0,10,18,40], 'excerpt':'1º E 2º'}]}
    def check(self): return verify_vertical_year_position(self.item,self.position,'s',self.document)
    def test_valid_vertical_cell(self): self.assertTrue(self.check())
    def test_wrong_years_and_text_are_rejected(self):
        self.position['years']=[1,3]; self.assertFalse(self.check()); self.position['years']=[1,2]
        self.page.text='1º E 3º'; self.assertFalse(self.check())
    def test_source_row_and_direction_are_required(self):
        self.item['evidence'][0]['bbox']=[20,50,100,80]; self.assertFalse(self.check())
        self.item['evidence'][0]['bbox']=[20,10,100,40]; self.page.direction=(1.,0.); self.assertFalse(self.check())
        self.page.direction=(0.,-1.); self.position['position_evidence'][0]['source_id']='other'; self.assertFalse(self.check())
    def test_range_requires_exact_explicit_years(self):
        self.page.text='6º ao 9º'; self.position['years']=[6,7,8,9]; self.position['position_evidence'][0]['excerpt']=self.page.text
        self.assertTrue(self.check()); self.position['years']=[6,9]; self.assertFalse(self.check())


if __name__ == '__main__': unittest.main()
