import copy
import unittest
from processing.speaker_boundary_refinement import refine, render

BASE = {'projection_type':'conversational_turn_grouping','segment_count':2,'turns':[
    {'segment_ids':['a'],'start_seconds':0.,'end_seconds':2.,'speaker':'SPEAKER_UNKNOWN','lane':'primary','text':'Hello. - No, thanks.','human_decisions':[]},
    {'segment_ids':['b'],'start_seconds':3.,'end_seconds':5.,'speaker':'SPEAKER_UNKNOWN','lane':'companion','text':'Hello again.','human_decisions':['distinct_spoken_events']} ]}
class RefinementTests(unittest.TestCase):
    def test_flag(self): self.assertTrue(refine(BASE)['turns'][0]['possible_multi_speaker'])
    def test_preservation(self):
        x=refine(BASE); self.assertEqual([t['text'] for t in x['turns']],[t['text'] for t in BASE['turns']]); self.assertEqual(x['turns'][1]['human_decisions'],['distinct_spoken_events'])
    def test_determinism(self): self.assertEqual(refine(BASE),refine(copy.deepcopy(BASE)))
    def test_duplicate_rejected(self):
        x=copy.deepcopy(BASE);x['turns'][1]['segment_ids']=['a'];self.assertRaises(ValueError,refine,x)
    def test_count_rejected(self):
        x=copy.deepcopy(BASE);x['segment_count']=3;self.assertRaises(ValueError,refine,x)
    def test_invalid_interval(self):
        x=copy.deepcopy(BASE);x['turns'][0]['end_seconds']=0.;self.assertRaises(ValueError,refine,x)
    def test_render(self): self.assertIn('Possible multi-speaker',render(refine(BASE)))
if __name__=='__main__': unittest.main()
