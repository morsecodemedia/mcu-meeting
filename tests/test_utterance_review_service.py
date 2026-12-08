"""Headless review service acceptance tests (10F.7C.1)."""
import copy
import json
import unittest

from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_review_service import (
    prepare_review_session, list_review_candidates, get_review_candidate,
    set_review_decision, export_review_draft,
)

FP = 'a' * 64


def fixture():
    segments = [
        {'id': 'application_audio:000000:0', 'source': 'application_audio', 'start_seconds': 1., 'end_seconds': 4., 'text': 'We should deploy the website'},
        {'id': 'microphone_audio:000000:0', 'source': 'microphone_audio', 'start_seconds': 2., 'end_seconds': 5., 'text': 'We should not deploy the website'},
        {'id': 'application_audio:000000:1', 'source': 'application_audio', 'start_seconds': 7., 'end_seconds': 9., 'text': 'Review the draft'},
        {'id': 'microphone_audio:000000:1', 'source': 'microphone_audio', 'start_seconds': 7., 'end_seconds': 9., 'text': 'Review the draft'},
    ]
    return build_review_manifest(FP, segments), segments


class ReviewServiceTests(unittest.TestCase):
    def test_prepare_and_page(self):
        m, s = fixture()
        state = prepare_review_session(m, s)
        page = list_review_candidates(state, m, s, limit=1)
        self.assertEqual(page['total'], 2)
        self.assertEqual(len(page['records']), 1)
        self.assertEqual(list_review_candidates(state, m, s, offset=2)['records'], [])

    def test_detail(self):
        m, s = fixture()
        state = prepare_review_session(m, s)
        detail = get_review_candidate(state, m, s, state['selected_candidate_ids'][0])
        self.assertIn('text', detail['application_segment'])
        self.assertIn('text', detail['microphone_segment'])

    def test_decision_and_clear(self):
        m, s = fixture()
        state = prepare_review_session(m, s)
        cid = state['selected_candidate_ids'][0]
        updated = set_review_decision(state, m, s, cid, 'distinct_spoken_events')
        self.assertEqual(state['decisions'], [])
        self.assertEqual(len(updated['decisions']), 1)
        exported = export_review_draft(updated, m, s)
        self.assertEqual(exported['decisions'][0]['method'], 'human_listening')
        cleared = set_review_decision(updated, m, s, cid, None)
        self.assertEqual(cleared['decisions'], [])

    def test_same_utterance(self):
        m, s = fixture()
        state = prepare_review_session(m, s)
        cid = state['selected_candidate_ids'][0]
        state = set_review_decision(state, m, s, cid, 'same_spoken_event')
        exported = export_review_draft(state, m, s)
        selected = next(r for r in exported['records'] if r['candidate_id'] == cid)
        self.assertEqual(selected['correspondence']['classification'], 'same_utterance_candidate')

    def test_observations_not_decisions(self):
        m, s = fixture()
        state = prepare_review_session(m, s, observations=[{'interval_seconds': [0, 6], 'finding': 'overlapping speech'}])
        result = export_review_draft(state, m, s)
        self.assertEqual(result['decisions'], [])
        self.assertTrue(all(r['correspondence']['classification'] == 'insufficient_correspondence_evidence' for r in result['records']))

    def test_scope(self):
        m, s = fixture()
        full = prepare_review_session(m, s)
        cid = full['selected_candidate_ids'][0]
        state = prepare_review_session(m, s, candidate_ids=[cid])
        self.assertEqual(list_review_candidates(state, m, s)['total'], 1)
        with self.assertRaises(ValueError):
            get_review_candidate(state, m, s, full['selected_candidate_ids'][1])
        with self.assertRaises(ValueError):
            set_review_decision(state, m, s, full['selected_candidate_ids'][1], 'same_spoken_event')

    def test_tampering_and_stale_manifest(self):
        m, s = fixture()
        state = prepare_review_session(m, s)
        bad = copy.deepcopy(state)
        bad['assembly_fingerprint'] = 'f' * 64
        with self.assertRaises(ValueError):
            export_review_draft(bad, m, s)
        changed = copy.deepcopy(s)
        changed[0]['text'] = 'Changed text'
        with self.assertRaises(ValueError):
            export_review_draft(state, m, changed)

    def test_invalid_and_duplicate(self):
        m, s = fixture()
        state = prepare_review_session(m, s)
        with self.assertRaises(ValueError):
            prepare_review_session(m, s, candidate_ids=[state['selected_candidate_ids'][0]] * 2)
        with self.assertRaises(ValueError):
            list_review_candidates(state, m, s, limit=0)
        with self.assertRaises(ValueError):
            set_review_decision(state, m, s, state['selected_candidate_ids'][0], 'invented')
        bad = copy.deepcopy(state)
        bad['decisions'] = [{'candidate_id': 'bogus'}]
        with self.assertRaises(ValueError):
            export_review_draft(bad, m, s)

    def test_deterministic_and_immutable(self):
        m, s = fixture()
        before = copy.deepcopy((m, s))
        a = prepare_review_session(m, s)
        b = prepare_review_session(m, list(reversed(s)))
        self.assertEqual(a, b)
        self.assertEqual((m, s), before)
        json.dumps(export_review_draft(a, m, s), allow_nan=False)

    def test_no_candidates(self):
        s = [{'id': 'application_audio:000000:0', 'source': 'application_audio', 'start_seconds': 0, 'end_seconds': 2, 'text': 'hello'}]
        m = build_review_manifest(FP, s)
        state = prepare_review_session(m, s)
        self.assertEqual(list_review_candidates(state, m, s)['total'], 0)
        self.assertEqual(export_review_draft(state, m, s)['records'], [])


if __name__ == '__main__':
    unittest.main()
