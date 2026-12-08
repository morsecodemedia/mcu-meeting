import copy
import json
import unittest
from processing.reconciliation_candidate_identity import candidate_identity
from processing.utterance_correspondence import evaluate_utterance_correspondence

FP = 'a' * 64


def fixture():
    app = {'id': 'application_audio:000000:0', 'source': 'application_audio',
           'start_seconds': 0.0, 'end_seconds': 4.0, 'text': 'We should deploy'}
    mic = {'id': 'microphone_audio:000000:0', 'source': 'microphone_audio',
           'start_seconds': 1.0, 'end_seconds': 5.0, 'text': 'We should deploy'}
    pair = {'application_segment_id': app['id'], 'microphone_segment_id': mic['id'],
            'overlap_start_us': 1000000, 'overlap_end_us': 4000000}
    pair['candidate_id'] = candidate_identity(FP, pair)
    return pair, app, mic


def review(pair, decision='distinct_spoken_events'):
    return {k: pair[k] for k in ('candidate_id', 'application_segment_id', 'microphone_segment_id',
                                'overlap_start_us', 'overlap_end_us')} | {
        'method': 'human_listening', 'decision': decision}


def attr(segment, speaker='SPEAKER_00', status='candidate'):
    return {'segment_id': segment['id'], 'source': segment['source'],
            'start_seconds': segment['start_seconds'], 'end_seconds': segment['end_seconds'],
            'status': status, 'speaker': speaker if status == 'candidate' else None,
            'coverage': .9, 'dominance': .95, 'simultaneous_speech_seconds': 0.,
            'mixed_overlap_seconds': 0.}


class CorrespondenceTests(unittest.TestCase):
    def call(self, pair=None, app=None, mic=None, **kwargs):
        p, a, m = fixture()
        return evaluate_utterance_correspondence(pair or p, app or a, mic or m,
                                                 assembly_fingerprint=FP, **kwargs)

    def test_no_review_stays_uncertain_even_identical_text(self):
        self.assertEqual(self.call()['classification'], 'insufficient_correspondence_evidence')

    def test_source_scoped_speaker_ids_not_matched(self):
        p, a, m = fixture()
        result = self.call(application_attribution=attr(a), microphone_attribution=attr(m))
        self.assertEqual(result['classification'], 'insufficient_correspondence_evidence')
        self.assertEqual(result['attribution_evidence']['application_audio']['speaker'], 'SPEAKER_00')

    def test_ambiguous_and_simultaneous_not_decisive(self):
        p, a, m = fixture()
        aa = attr(a, status='ambiguous')
        aa['simultaneous_speech_seconds'] = 1.0
        self.assertEqual(self.call(application_attribution=aa)['classification'], 'insufficient_correspondence_evidence')

    def test_review_distinct(self):
        p, _, _ = fixture()
        self.assertEqual(self.call(human_review=review(p))['classification'], 'different_utterance_evidence')

    def test_review_same(self):
        p, _, _ = fixture()
        self.assertEqual(self.call(human_review=review(p, 'same_spoken_event'))['classification'], 'same_utterance_candidate')

    def test_review_binding_rejected(self):
        p, _, _ = fixture()
        r = review(p)
        r['overlap_end_us'] += 1
        with self.assertRaises(ValueError):
            self.call(human_review=r)

    def test_review_method_rejected(self):
        p, _, _ = fixture()
        r = review(p)
        r['method'] = 'model_inference'
        with self.assertRaises(ValueError):
            self.call(human_review=r)

    def test_bad_identity(self):
        p, _, _ = fixture()
        p['candidate_id'] = 'f' * 64
        with self.assertRaises(ValueError):
            self.call(pair=p)

    def test_bad_source(self):
        p, a, m = fixture()
        m['source'] = 'application_audio'
        with self.assertRaises(ValueError):
            self.call(mic=m)

    def test_bad_interval(self):
        p, a, m = fixture()
        m['start_seconds'] = float('nan')
        with self.assertRaises(ValueError):
            self.call(mic=m)

    def test_bad_attribution(self):
        p, a, m = fixture()
        aa = attr(a)
        aa['coverage'] = 2.0
        with self.assertRaises(ValueError):
            self.call(application_attribution=aa)

    def test_deterministic_immutable_json(self):
        p, a, m = fixture()
        r = review(p)
        before = copy.deepcopy((p, a, m, r))
        result = self.call(human_review=r)
        self.assertEqual(result, self.call(human_review=r))
        self.assertEqual((p, a, m, r), before)
        json.dumps(result, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
