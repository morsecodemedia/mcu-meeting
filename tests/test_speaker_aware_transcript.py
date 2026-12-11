import copy
import unittest
from processing.speaker_aware_transcript import build, render


def fixture():
    segments=[]
    rows=[]
    for i, (status, label, source) in enumerate([
        ('candidate','SPEAKER_04','application_audio'),
        ('candidate','SPEAKER_04','application_audio'),
        ('ambiguous',None,'application_audio'),
        ('unresolved',None,'microphone_audio')]):
        sid=f'{source}:000000:{i}'
        segments.append(dict(id=sid,source=source,start_seconds=float(i),end_seconds=float(i)+0.8,
                             text='hello',speaker='unresolved',candidate_evidence=[],overlap_with_other_source=False))
        rows.append(dict(segment_id=sid,source=source,start_seconds=float(i),end_seconds=float(i)+0.8,
                         status=status,speaker=label,reasons=[]))
    source=dict(session_id='test',assembly_fingerprint='a'*64,human_review_publication_fingerprint='b'*64,
                segment_count=4,segments=segments)
    return source,dict(attributions=rows)

class SpeakerAwareTests(unittest.TestCase):
    def build(self, s=None, a=None):
        x,y=fixture()
        return build(s or x,a or y,attribution_fingerprint='c'*64,evidence_level='legacy_experimental')
    def test_conservation(self):
        d=self.build()
        self.assertEqual(d['segment_count'],4)
        self.assertEqual(sum(len(t['segment_ids']) for t in d['turns']),4)
    def test_candidate_provisional(self):
        d=self.build()
        self.assertEqual(d['status_counts'],dict(candidate=2,ambiguous=1,unresolved=1))
        self.assertTrue(d['segments'][0]['speaker_provisional'])
        self.assertEqual(d['segments'][2]['speaker'],'SPEAKER_UNKNOWN')
    def test_determinism(self):
        self.assertEqual(self.build(),self.build())
    def test_missing_rejected(self):
        s,a=fixture();a['attributions'].pop()
        with self.assertRaises(ValueError): self.build(s,a)
    def test_duplicate_rejected(self):
        s,a=fixture();a['attributions'].append(copy.deepcopy(a['attributions'][0]))
        with self.assertRaises(ValueError): self.build(s,a)
    def test_invalid_candidate_rejected(self):
        s,a=fixture();a['attributions'][0]['speaker']='SPEAKER_UNKNOWN'
        with self.assertRaises(ValueError): self.build(s,a)
    def test_metadata_mismatch_rejected(self):
        s,a=fixture();a['attributions'][0]['start_seconds']=50
        with self.assertRaises(ValueError): self.build(s,a)
    def test_no_cross_status_grouping(self):
        d=self.build()
        self.assertEqual(len(d['turns']),3)
    def test_markdown(self):
        md=render(self.build())
        self.assertIn('SPEAKER_04 (provisional)',md)
        self.assertIn('SPEAKER_UNKNOWN',md)

if __name__=='__main__': unittest.main()
