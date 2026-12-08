"""10F.7B bounded human review binding tests."""
import copy
import json
import unittest

from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_review_binding import build_utterance_review_bindings

FP = 'a' * 64


def fixture():
    segments = [
        {'id': 'application_audio:000000:0', 'source': 'application_audio', 'start_seconds': 1., 'end_seconds': 4., 'text': 'We should deploy the website'},
        {'id': 'microphone_audio:000000:0', 'source': 'microphone_audio', 'start_seconds': 2., 'end_seconds': 5., 'text': 'We should not deploy the website'},
        {'id': 'application_audio:000000:1', 'source': 'application_audio', 'start_seconds': 7., 'end_seconds': 9., 'text': 'Review the draft'},
        {'id': 'microphone_audio:000000:1', 'source': 'microphone_audio', 'start_seconds': 7., 'end_seconds': 9., 'text': 'Review the draft'},
    ]
    return build_review_manifest(FP, segments), segments


def decision(candidate, value='distinct_spoken_events'):
    return {k: candidate[k] for k in ('candidate_id', 'application_segment_id', 'microphone_segment_id', 'overlap_start_us', 'overlap_end_us')} | {'method': 'human_listening', 'decision': value}


class ReviewBindingTests(unittest.TestCase):
    def test_no_decisions(self):
        m, s = fixture()
        out = build_utterance_review_bindings(m, s)
        self.assertEqual(out['candidate_count'], 2)
        self.assertEqual(out['classification_counts']['insufficient_correspondence_evidence'], 2)

    def test_observations_not_decisions(self):
        m, s = fixture()
        out = build_utterance_review_bindings(m, s, observations=[{'interval_seconds': [0, 6], 'finding': 'different_speakers_or_overlapping_speech'}])
        self.assertEqual(out['decision_count'], 0)
        self.assertEqual(out['records'][0]['observation_indices'], [0])
        self.assertEqual(out['classification_counts']['insufficient_correspondence_evidence'], 2)

    def test_explicit_decision(self):
        m, s = fixture()
        c = next(c for w in m['windows'] for c in w['candidates'])
        out = build_utterance_review_bindings(m, s, decisions=[decision(c)])
        self.assertEqual(out['classification_counts']['different_utterance_evidence'], 1)
        self.assertEqual(out['classification_counts']['insufficient_correspondence_evidence'], 1)

    def test_same_review(self):
        m, s = fixture()
        c = next(c for w in m['windows'] for c in w['candidates'])
        out = build_utterance_review_bindings(m, s, decisions=[decision(c, 'same_spoken_event')])
        self.assertEqual(out['classification_counts']['same_utterance_candidate'], 1)

    def test_duplicate_decisions_rejected(self):
        m, s = fixture()
        c = next(c for w in m['windows'] for c in w['candidates'])
        with self.assertRaises(ValueError):
            build_utterance_review_bindings(m, s, decisions=[decision(c), decision(c, 'same_spoken_event')])

    def test_stale_manifest_rejected(self):
        m, s = fixture()
        s = copy.deepcopy(s)
        s[0]['text'] = 'Changed transcript'
        with self.assertRaises(ValueError):
            build_utterance_review_bindings(m, s)

    def test_binding_tamper_rejected(self):
        m, s = fixture()
        c = next(c for w in m['windows'] for c in w['candidates'])
        d = decision(c)
        d['overlap_end_us'] += 1
        with self.assertRaises(ValueError):
            build_utterance_review_bindings(m, s, decisions=[d])

    def test_unknown_candidate_rejected(self):
        m, s = fixture()
        c = next(c for w in m['windows'] for c in w['candidates'])
        d = decision(c)
        d['candidate_id'] = 'f' * 64
        with self.assertRaises(ValueError):
            build_utterance_review_bindings(m, s, decisions=[d])

    def test_invalid_observation_rejected(self):
        m, s = fixture()
        for value in ([2, 2], [-1, 3], [0, float('nan')]):
            with self.subTest(value=value), self.assertRaises(ValueError):
                build_utterance_review_bindings(m, s, observations=[{'interval_seconds': value, 'finding': 'overlap'}])

    def test_determinism_immutability(self):
        m, s = fixture()
        obs = [{'interval_seconds': [6, 10], 'finding': 'overlap'}, {'interval_seconds': [0, 6], 'finding': 'overlap'}]
        before = copy.deepcopy((m, s, obs))
        a = build_utterance_review_bindings(m, s, observations=obs)
        b = build_utterance_review_bindings(m, list(reversed(s)), observations=list(reversed(obs)))
        self.assertEqual(a, b)
        self.assertEqual((m, s, obs), before)
        json.dumps(a, allow_nan=False)


if __name__ == '__main__':
    unittest.main()
