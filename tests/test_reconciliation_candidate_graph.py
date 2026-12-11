"""Pure graph tests; source-bound verification is delegated to existing planner."""
import copy
import json
import unittest
from processing.reconciliation_candidate_graph import build_candidate_graph


def fixture(decisions=('same_spoken_event', 'distinct_spoken_events', None)):
    pairs = [('a0','m0'), ('a1','m0'), ('a2','m2')]
    records = []
    mapping = {'same_spoken_event':'duplicate_resolution_consideration',
               'distinct_spoken_events':'preserve_both', None:'requires_review'}
    for i, ((a,m), decision) in enumerate(zip(pairs, decisions)):
        records.append({'candidate_id':f'c{i}',
                        'application_segment_id':f'application_audio:{a}',
                        'microphone_segment_id':f'microphone_audio:{m}',
                        'disposition':mapping[decision], 'human_decision':decision,
                        'review_scope':'selected',
                        'shared_segment_candidate_ids':(['c1'] if i == 0 else ['c0'] if i == 1 else [])})
    return {'schema_version':1,'assembly_fingerprint':'a'*64,
            'publication_fingerprint':'b'*64, 'candidate_count':3,
            'selected_count':3, 'decision_count':sum(x is not None for x in decisions),
            'disposition_counts':{k:sum(r['disposition']==k for r in records)
                                  for k in ('duplicate_resolution_consideration','preserve_both','requires_review')},
            'shared_segment_candidate_count':2,'records':records}


class GraphTests(unittest.TestCase):
    def test_components_and_competing_decisions(self):
        graph = build_candidate_graph(fixture())
        self.assertEqual(graph['component_count'], 2)
        self.assertEqual(graph['connected_segment_count'], 5)
        self.assertEqual(graph['shared_segment_candidate_count'], 2)
        self.assertEqual(graph['mixed_decision_candidate_ids'], ['c0','c1'])
        self.assertEqual(graph['duplicate_consideration_candidate_ids'], ['c0'])
        self.assertEqual(sorted(c['candidate_count'] for c in graph['components']), [1,2])

    def test_determinism_and_immutability(self):
        p = fixture(); original = copy.deepcopy(p)
        a = build_candidate_graph(p)
        q = copy.deepcopy(p); q['records'].reverse()
        self.assertEqual(a, build_candidate_graph(q))
        self.assertEqual(p, original)
        json.dumps(a, allow_nan=False)

    def test_no_decisions(self):
        p = fixture((None,None,None))
        g = build_candidate_graph(p)
        self.assertEqual(g['mixed_decision_candidate_ids'], [])
        self.assertEqual(g['duplicate_consideration_candidate_ids'], [])

    def test_reject_duplicate_id(self):
        p=fixture(); p['records'][1]['candidate_id']='c0'
        with self.assertRaises(ValueError): build_candidate_graph(p)

    def test_reject_stale_relationship(self):
        p=fixture(); p['records'][0]['shared_segment_candidate_ids']=[]
        with self.assertRaises(ValueError): build_candidate_graph(p)

    def test_reject_inconsistent_decision(self):
        p=fixture(); p['records'][0]['disposition']='preserve_both'
        with self.assertRaises(ValueError): build_candidate_graph(p)

    def test_reject_wrong_count(self):
        p=fixture(); p['candidate_count']=4
        with self.assertRaises(ValueError): build_candidate_graph(p)


if __name__ == '__main__': unittest.main()
