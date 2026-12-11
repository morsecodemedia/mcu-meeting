import copy
import unittest
from processing.conversational_boundary_refinement import refine

class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.data = {'projection_type':'speaker_boundary_refinement','turn_count':1,'segment_count':2,
                     'turns':[{'lane':'primary','source':'application_audio','speaker':'SPEAKER_UNKNOWN',
                               'start_seconds':1.,'end_seconds':4.,'text':'- Okay, so. - So yeah, we can do this.',
                               'segment_ids':['application_audio:000000:1','application_audio:000000:2'],
                               'human_decisions':['same_spoken_event'],'boundary_review_reasons':['internal_dialogue_marker']}]}
    def test_proposal_and_conservation(self):
        before=copy.deepcopy(self.data)
        report, md=refine(self.data)
        self.assertEqual(report['proposed_count'],1)
        self.assertEqual(report['segment_count'],2)
        self.assertEqual(report['proposals'][0]['status'],'proposed_unverified')
        self.assertIn('same_spoken_event',md)
        self.assertEqual(self.data,before)
    def test_deterministic(self):
        self.assertEqual(refine(self.data),refine(self.data))
    def test_duplicate_rejected(self):
        self.data['turns'][0]['segment_ids'][1]=self.data['turns'][0]['segment_ids'][0]
        with self.assertRaises(ValueError): refine(self.data)
    def test_count_rejected(self):
        self.data['segment_count']=3
        with self.assertRaises(ValueError): refine(self.data)
    def test_long_only_not_split(self):
        self.data['turns'][0]['text']='A long uninterrupted monologue.'
        self.data['turns'][0]['boundary_review_reasons']=['long_unknown_speaker_passage']
        self.assertEqual(refine(self.data)[0]['proposed_count'],0)

if __name__=='__main__': unittest.main()
