import copy
import unittest
from processing.microphone_review_selection import review_manifest_temporal

HASH = 'a' * 64

def report(n=100, classifier=None):
    return {'session_id': 'test', 'source_sha256': {'application': HASH, 'microphone': HASH},
            'windows': [{'id': f'w{i:03}', 'start_seconds': i*8, 'end_seconds': (i+1)*8,
                         'result': {'evaluation': {'classification': (classifier(i) if classifier else ('remote_leakage_candidate' if i%2 else 'mixed_or_uncertain'))}}}
                        for i in range(n)]}

class SelectionTests(unittest.TestCase):
    def test_distribution(self):
        out=review_manifest_temporal(report(), count=20)
        self.assertEqual([b['selected'] for b in out['coverage']['bins']], [4]*5)
        self.assertEqual(len(out['windows']), 20)
        self.assertEqual(len({w['id'] for w in out['windows']}),20)
    def test_determinism_and_immutability(self):
        r=report(); old=copy.deepcopy(r)
        self.assertEqual(review_manifest_temporal(r),review_manifest_temporal(r))
        self.assertEqual(r,old)
    def test_input_order_independent(self):
        r=report(); rev=copy.deepcopy(r); rev['windows'].reverse()
        self.assertEqual(review_manifest_temporal(r),review_manifest_temporal(rev))
    def test_single_class(self):
        out=review_manifest_temporal(report(classifier=lambda i:'mixed_or_uncertain'))
        self.assertEqual(len(out['windows']),20)
        self.assertTrue(any('single_or_no_class' in x for x in out['limitations']))
    def test_sparse_bins(self):
        r=report(10); r['windows']=[r['windows'][0],r['windows'][-1]]
        out=review_manifest_temporal(r,count=2)
        self.assertEqual(len(out['windows']),2)
        self.assertTrue(any('shortfall' in x for x in out['limitations']))
    def test_count_larger_than_available(self):
        self.assertEqual(len(review_manifest_temporal(report(3),count=20)['windows']),3)
    def test_all_labels_unset(self):
        self.assertTrue(all(w['human_review'] is None for w in review_manifest_temporal(report())['windows']))
    def test_duplicate_id(self):
        r=report();r['windows'][1]['id']=r['windows'][0]['id']
        with self.assertRaises(ValueError): review_manifest_temporal(r)
    def test_bad_interval(self):
        r=report();r['windows'][0]['end_seconds']=0
        with self.assertRaises(ValueError): review_manifest_temporal(r)
    def test_nan(self):
        r=report();r['windows'][0]['start_seconds']=float('nan')
        with self.assertRaises(ValueError): review_manifest_temporal(r)
    def test_bad_class(self):
        r=report();r['windows'][0]['result']['evaluation']['classification']='local'
        with self.assertRaises(ValueError): review_manifest_temporal(r)
    def test_bad_hash(self):
        r=report();r['source_sha256']['microphone']='bad'
        with self.assertRaises(ValueError): review_manifest_temporal(r)
    def test_bad_counts(self):
        for kwargs in ({'count':0},{'bins':0},{'count':True},{'bins':1.5}):
            with self.assertRaises(ValueError): review_manifest_temporal(report(),**kwargs)
    def test_empty(self):
        with self.assertRaises(ValueError): review_manifest_temporal(report(0))
    def test_metadata(self):
        out=review_manifest_temporal(report(),count=20,bins=5)
        self.assertEqual(out['selection_method'],'classification_temporal_stratified_v1')
        self.assertEqual(out['coverage']['end_seconds'],800)
        self.assertEqual(out['source_sha256']['application'],HASH)

if __name__=='__main__': unittest.main()
