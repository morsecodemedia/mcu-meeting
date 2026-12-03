import copy
import json
import unittest

from processing.speaker_resolution import resolve_speakers

SID = 'session-1'


def fixture():
    transcript = {'segments': [
        {'id': 'a', 'source': 'application_audio', 'start_seconds': 0., 'end_seconds': 3., 'text': 'Hello'},
        {'id': 'b', 'source': 'application_audio', 'start_seconds': 3., 'end_seconds': 5., 'text': 'There'},
        {'id': 'c', 'source': 'microphone_audio', 'start_seconds': 0., 'end_seconds': 3., 'text': 'Echo'},
        {'id': 'd', 'source': 'application_audio', 'start_seconds': 5., 'end_seconds': 7., 'text': 'Maybe'},
    ], 'findings': []}
    attribution = {'schema_version': 1, 'reviewed_clusters': ['SPEAKER_00'], 'mixed_clusters': [], 'attributions': [
        {'segment_id': s['id'], 'source': s['source'], 'start_seconds': s['start_seconds'], 'end_seconds': s['end_seconds'],
         'status': 'ambiguous' if s['id'] == 'd' else 'unresolved' if s['id'] == 'c' else 'candidate',
         'speaker': 'SPEAKER_00' if s['id'] in ('a', 'b') else None}
        for s in transcript['segments']]}
    mapping = {'schema_version': 1, 'session_id': SID, 'source': 'application_audio', 'review_method': 'human_listening',
               'speakers': {'SPEAKER_00': {'name': 'Test Person', 'role': 'Developer'}}}
    return transcript, attribution, mapping


class SpeakerResolutionTests(unittest.TestCase):
    def run_resolver(self, transcript=None, attribution=None, mapping=None, findings=None):
        a, b, c = fixture()
        return resolve_speakers(transcript if transcript is not None else a,
                                attribution if attribution is not None else b,
                                mapping if mapping is not None else c,
                                session_id=SID, findings=findings)

    def test_named_candidates(self):
        rows = self.run_resolver()['resolved_segments']
        self.assertEqual([r['status'] for r in rows], ['named_candidate', 'named_candidate', 'unresolved', 'ambiguous'])
        self.assertEqual(rows[0]['speaker_name'], 'Test Person')
        self.assertEqual(rows[0]['anonymous_speaker'], 'SPEAKER_00')
        self.assertIsNone(rows[2]['speaker_name'])
        self.assertEqual(rows[0]['segment']['text'], 'Hello')

    def test_reconciliation_impact_same_source_and_half_open(self):
        findings = [
            {'type': 'boundary_spanning', 'segment': {'source': 'application_audio', 'start_seconds': 2., 'end_seconds': 4.}},
            {'type': 'timing_out_of_bounds', 'segment': {'source': 'microphone_audio', 'start_seconds': 0., 'end_seconds': 3.}},
            {'type': 'context_only', 'segment': {'source': 'application_audio', 'start_seconds': 0., 'end_seconds': 7.}},
        ]
        rows = self.run_resolver(findings=findings)['resolved_segments']
        self.assertEqual([r['status'] for r in rows], ['needs_review', 'needs_review', 'unresolved', 'ambiguous'])
        self.assertEqual(rows[0]['reconciliation_finding_indices'], [0])
        self.assertEqual(rows[1]['reconciliation_finding_indices'], [0])
        self.assertEqual(rows[2]['reconciliation_finding_indices'], [1])
        findings[0]['segment'].update(start_seconds=3., end_seconds=4.)
        rows = self.run_resolver(findings=findings)['resolved_segments']
        self.assertEqual(rows[0]['status'], 'named_candidate')

    def test_unknown_mapping_cluster(self):
        a, b, c = fixture()
        c['speakers']['SPEAKER_99'] = {'name': 'Other', 'role': 'Dev'}
        with self.assertRaises(ValueError):
            self.run_resolver(mapping=c)

    def test_duplicate_names(self):
        a, b, c = fixture()
        b['reviewed_clusters'].append('SPEAKER_01')
        c['speakers']['SPEAKER_01'] = {'name': ' test person ', 'role': 'Dev'}
        with self.assertRaises(ValueError):
            self.run_resolver(attribution=b, mapping=c)

    def test_session_mismatch(self):
        a, b, c = fixture()
        c['session_id'] = 'other'
        with self.assertRaises(ValueError):
            self.run_resolver(mapping=c)

    def test_duplicate_segment_ids(self):
        a, b, c = fixture()
        a['segments'].append(copy.deepcopy(a['segments'][0]))
        with self.assertRaises(ValueError):
            self.run_resolver(transcript=a)

    def test_attribution_mismatch(self):
        a, b, c = fixture()
        b['attributions'][0]['start_seconds'] = 0.1
        with self.assertRaises(ValueError):
            self.run_resolver(attribution=b)

    def test_missing_or_extra_attribution(self):
        a, b, c = fixture()
        b['attributions'][0]['segment_id'] = 'missing'
        with self.assertRaises(ValueError):
            self.run_resolver(attribution=b)

    def test_invalid_finding(self):
        with self.assertRaises(ValueError):
            self.run_resolver(findings=[{'type': 'boundary_spanning', 'segment': {'source': 'application_audio', 'start_seconds': 2., 'end_seconds': float('nan')}}])

    def test_unmapped_candidate(self):
        a, b, c = fixture()
        c['speakers'] = {'SPEAKER_00': {'name': 'Test Person', 'role': 'Developer'}}
        b['reviewed_clusters'].append('SPEAKER_01')
        b['attributions'][1]['speaker'] = 'SPEAKER_01'
        rows = self.run_resolver(attribution=b, mapping=c)['resolved_segments']
        self.assertEqual(rows[1]['status'], 'unresolved')

    def test_determinism_and_immutability(self):
        a, b, c = fixture()
        before = copy.deepcopy((a, b, c))
        first = self.run_resolver(a, b, c)
        second = self.run_resolver(a, b, c)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual((a, b, c), before)
        first['resolved_segments'][0]['segment']['text'] = 'Changed'
        self.assertEqual(a['segments'][0]['text'], 'Hello')

    def test_candidate_wrong_source_not_named(self):
        a, b, c = fixture()
        b['attributions'][2]['status'] = 'candidate'
        b['attributions'][2]['speaker'] = 'SPEAKER_00'
        rows = self.run_resolver(attribution=b)['resolved_segments']
        self.assertEqual(rows[2]['status'], 'unresolved')

    def test_invalid_interval(self):
        a, b, c = fixture()
        a['segments'][0]['end_seconds'] = 0.
        b['attributions'][0]['end_seconds'] = 0.
        b['attributions'][0]['status'] = 'invalid'
        b['attributions'][0]['speaker'] = None
        rows = self.run_resolver(a, b, c)['resolved_segments']
        self.assertEqual(rows[0]['status'], 'invalid')


if __name__ == '__main__':
    unittest.main()
