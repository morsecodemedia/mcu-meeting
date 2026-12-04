import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import wave
from unittest.mock import patch

from processing.microphone_session_evidence import analyze_session, review_manifest, main


def write_wav(path, *, rate=1000, frames=4000, channels=1):
    with wave.open(str(path), 'wb') as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((b'\x00\x00' * channels) * frames)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fake_measure(a, m, rate, *, source_ref):
    return {'schema_version': 1, 'evaluation': {'classification': 'mixed_or_uncertain'},
            'measurements': {'lag_seconds': None}, 'diagnostics': {'lag_usable': False}}


class SessionEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.app, self.mic = root/'app.wav', root/'mic.wav'
        write_wav(self.app)
        write_wav(self.mic)

    def analyze(self, **kw):
        with patch('processing.microphone_session_evidence.measure_microphone_window', side_effect=fake_measure):
            return analyze_session(self.app, self.mic, window_seconds=1, **kw)

    def test_bounded_windows(self):
        report = self.analyze()
        self.assertEqual(len(report['windows']), 4)
        self.assertEqual(report['windows'][3]['start_frame'], 3000)

    def test_deterministic_and_immutable(self):
        before = digest(self.app), digest(self.mic)
        self.assertEqual(self.analyze(), self.analyze())
        self.assertEqual(before, (digest(self.app), digest(self.mic)))

    def test_hash_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'hash mismatch'):
            self.analyze(expected_hashes={'application': '0'*64, 'microphone': '0'*64})

    def test_hash_match(self):
        report = self.analyze(expected_hashes={'application': digest(self.app), 'microphone': digest(self.mic)})
        self.assertEqual(len(report['windows']), 4)

    def test_distinct_tracks(self):
        with self.assertRaises(ValueError):
            analyze_session(self.app, self.app)

    def test_reject_oversized_window(self):
        with self.assertRaises(ValueError):
            analyze_session(self.app, self.mic, window_seconds=12.1)

    def test_reject_overlapping_stride(self):
        with self.assertRaises(ValueError):
            analyze_session(self.app, self.mic, window_seconds=2, stride_seconds=1)

    def test_window_count_bound(self):
        with self.assertRaises(ValueError):
            self.analyze(max_windows=3)

    def test_rate_mismatch(self):
        write_wav(self.mic, rate=2000)
        with self.assertRaises(ValueError):
            self.analyze()

    def test_invalid_format(self):
        write_wav(self.mic, channels=2)
        with self.assertRaises(ValueError):
            self.analyze()

    def test_shorter_track(self):
        write_wav(self.mic, frames=2500)
        report = self.analyze()
        self.assertEqual(len(report['windows']), 2)
        self.assertEqual(report['audio']['trailing_common_frames_excluded'], 500)

    def test_review_unlabeled(self):
        review = review_manifest(self.analyze(), count=3)
        self.assertEqual(len(review['windows']), 3)
        self.assertTrue(all(x['human_review'] is None for x in review['windows']))

    def test_review_stratification(self):
        report = self.analyze()
        report['windows'][1]['result']['evaluation']['classification'] = 'remote_leakage_candidate'
        ids = [x['id'] for x in review_manifest(report, count=3)['windows']]
        self.assertEqual(ids, ['window-000000', 'window-000001', 'window-000002'])

    def test_no_overwrite_cli(self):
        outdir = Path(self.tmp.name)/'results'
        outdir.mkdir()
        output = outdir/'report.json'
        output.write_text('existing')
        with patch('processing.microphone_session_evidence.measure_microphone_window', side_effect=fake_measure):
            with self.assertRaises(FileExistsError):
                main([str(self.app), str(self.mic), '--window-seconds', '1', '--output', str(output)])
        self.assertEqual(output.read_text(), 'existing')

    def test_cli_report(self):
        outdir = Path(self.tmp.name)/'results'
        outdir.mkdir()
        output = outdir/'report.json'
        review = outdir/'review.json'
        with patch('processing.microphone_session_evidence.measure_microphone_window', side_effect=fake_measure):
            main([str(self.app), str(self.mic), '--window-seconds', '1', '--output', str(output), '--review-output', str(review)])
        self.assertEqual(len(json.loads(output.read_text())['windows']), 4)
        self.assertEqual(len(json.loads(review.read_text())['windows']), 4)


if __name__ == '__main__':
    unittest.main()
