import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from processing.transcript_export import build_transcript_export, render_markdown, main

FP = 'a' * 64
REVIEW = 'b' * 64


def fixture():
    segments = [
        {'id': 'application_audio:0', 'source': 'application_audio', 'start_seconds': 0., 'end_seconds': 2., 'text': 'Remote voice'},
        {'id': 'microphone_audio:0', 'source': 'microphone_audio', 'start_seconds': 1., 'end_seconds': 3., 'text': 'Local or leaked voice'},
        {'id': 'microphone_audio:1', 'source': 'microphone_audio', 'start_seconds': 4., 'end_seconds': 5., 'text': 'Another voice'},
    ]
    plan = {'assembly_fingerprint': FP, 'publication_fingerprint': REVIEW,
            'source_transcript_sha256': 'c'*64, 'candidate_manifest_sha256': 'd'*64,
            'human_review_sha256': 'e'*64, 'candidate_count': 1, 'decision_count': 1,
            'disposition_counts': {'preserve_both': 1, 'requires_review': 0, 'duplicate_resolution_consideration': 0},
            'records': [{'candidate_id': 'f'*64, 'application_segment_id': segments[0]['id'],
                         'microphone_segment_id': segments[1]['id'], 'human_decision': 'distinct_spoken_events',
                         'disposition': 'preserve_both', 'independent_resolution_blocked': True}]}
    return segments, plan


class TranscriptExportTests(unittest.TestCase):
    def test_all_segments_preserved(self):
        segments, plan = fixture()
        before = copy.deepcopy((segments, plan))
        doc = build_transcript_export(segments, plan, session_id='session')
        self.assertEqual(doc['segment_count'], 3)
        self.assertEqual([s['text'] for s in doc['segments']], [s['text'] for s in segments])
        self.assertEqual((segments, plan), before)
        self.assertEqual(doc, build_transcript_export(segments, plan, session_id='session'))
        json.dumps(doc, allow_nan=False)

    def test_overlap_and_review(self):
        segments, plan = fixture()
        doc = build_transcript_export(segments, plan, session_id='session')
        self.assertEqual([s['overlap_with_other_source'] for s in doc['segments']], [True, True, False])
        self.assertEqual(doc['segments'][0]['candidate_evidence'][0]['human_decision'], 'distinct_spoken_events')
        self.assertIn('human review: distinct_spoken_events', render_markdown(doc))

    def test_unreviewed_kept(self):
        segments, plan = fixture()
        plan['records'][0]['human_decision'] = None
        plan['records'][0]['disposition'] = 'requires_review'
        doc = build_transcript_export(segments, plan, session_id='session')
        self.assertEqual(doc['segment_count'], 3)
        self.assertNotIn('human review:', render_markdown(doc))

    def test_reject_missing_segment(self):
        segments, plan = fixture()
        plan['records'][0]['microphone_segment_id'] = 'missing'
        with self.assertRaises(ValueError):
            build_transcript_export(segments, plan, session_id='session')

    def test_reject_duplicate_segment(self):
        segments, plan = fixture()
        with self.assertRaises(ValueError):
            build_transcript_export(segments + [segments[0]], plan, session_id='session')

    def test_no_overwrite(self):
        segments, plan = fixture()
        doc = build_transcript_export(segments, plan, session_id='session')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / 'sessions'
            sessions.mkdir()
            out = root / 'output'
            out.mkdir()
            (out / 'transcript.json').write_text('existing')
            with patch('processing.transcript_export.export_verified_transcript', return_value=(doc, render_markdown(doc))):
                with self.assertRaises(SystemExit):
                    main(['session', '--sessions-root', str(sessions), '--assembly-fingerprint', FP,
                          '--review-fingerprint', REVIEW, '--output-dir', str(out)])
            self.assertEqual((out / 'transcript.json').read_text(), 'existing')
            self.assertFalse((out / 'transcript.md').exists())

    def test_exclusive_output(self):
        segments, plan = fixture()
        doc = build_transcript_export(segments, plan, session_id='session')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / 'sessions'
            sessions.mkdir()
            out = root / 'output'
            out.mkdir()
            with patch('processing.transcript_export.export_verified_transcript', return_value=(doc, render_markdown(doc))):
                main(['session', '--sessions-root', str(sessions), '--assembly-fingerprint', FP,
                      '--review-fingerprint', REVIEW, '--output-dir', str(out)])
            self.assertEqual(json.loads((out / 'transcript.json').read_text())['segment_count'], 3)
            self.assertIn('Remote voice', (out / 'transcript.md').read_text())
            self.assertEqual((out / 'transcript.md').stat().st_mode & 0o777, 0o600)


if __name__ == '__main__':
    unittest.main()
