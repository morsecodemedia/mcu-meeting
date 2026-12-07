import copy
import hashlib
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from processing import microphone_targeted_subwindows as m


class TargetedTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = self.root / 'application.wav'
        self.mic = self.root / 'microphone.wav'
        for path in (self.app, self.mic):
            with wave.open(str(path), 'wb') as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(100)
                f.writeframes(b'\x00\x00' * 16000)
        self.manifest = {'session_id': 'test', 'source_sha256': {
            'application': hashlib.sha256(self.app.read_bytes()).hexdigest(),
            'microphone': hashlib.sha256(self.mic.read_bytes()).hexdigest()},
            'windows': [{'id': wid, 'start_seconds': i*8., 'end_seconds': (i+1)*8.,
                         'human_review': None} for i, wid in enumerate(m.TARGETS)]}

    def fake(self, *args, **kwargs):
        return {'evaluation': {'classification': 'mixed_or_uncertain'}, 'diagnostics': {'lag_usable': False}}

    def test_40_windows(self):
        with patch.object(m, 'measure_microphone_window', side_effect=self.fake):
            result = m.analyze_targeted(self.app, self.mic, self.manifest)
        self.assertEqual(len(result['windows']), 40)
        self.assertEqual(result['counts']['mixed_or_uncertain'], 40)
        self.assertEqual(result['windows'][0]['end_seconds']-result['windows'][0]['start_seconds'], 2)

    def test_deterministic_and_immutable(self):
        original = copy.deepcopy(self.manifest)
        with patch.object(m, 'measure_microphone_window', side_effect=self.fake):
            a = m.analyze_targeted(self.app, self.mic, self.manifest)
            b = m.analyze_targeted(self.app, self.mic, self.manifest)
        self.assertEqual(a, b)
        self.assertEqual(self.manifest, original)

    def test_hash_mismatch(self):
        self.manifest['source_sha256']['microphone'] = '0'*64
        with self.assertRaisesRegex(ValueError, 'hashes'):
            m.analyze_targeted(self.app, self.mic, self.manifest)

    def test_missing_parent(self):
        self.manifest['windows'].pop()
        with self.assertRaisesRegex(ValueError, 'Missing'):
            m._validate_manifest(self.manifest)

    def test_duplicate_parent(self):
        self.manifest['windows'].append(copy.deepcopy(self.manifest['windows'][0]))
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            m._validate_manifest(self.manifest)

    def test_bad_interval(self):
        self.manifest['windows'][0]['end_seconds'] += 1
        with self.assertRaisesRegex(ValueError, 'eight-second'):
            m._validate_manifest(self.manifest)

    def test_out_of_bounds(self):
        self.manifest['windows'][-1]['end_seconds'] = 160
        self.manifest['windows'][-1]['start_seconds'] = 152
        with patch.object(m, 'measure_microphone_window', side_effect=self.fake):
            # 160s is valid; force outside source.
            self.manifest['windows'][-1]['start_seconds'] = 160
            self.manifest['windows'][-1]['end_seconds'] = 168
            with self.assertRaisesRegex(ValueError, 'Parent interval'):
                m.analyze_targeted(self.app, self.mic, self.manifest)

    def test_review_count_and_labels(self):
        with patch.object(m, 'measure_microphone_window', side_effect=self.fake):
            report = m.analyze_targeted(self.app, self.mic, self.manifest)
        review = m.select_review(report, count=10)
        self.assertEqual(len(review['windows']), 10)
        self.assertEqual(len({w['parent_id'] for w in review['windows']}), 10)
        self.assertTrue(all(w['human_review'] is None for w in review['windows']))

    def test_review_small_count(self):
        with patch.object(m, 'measure_microphone_window', side_effect=self.fake):
            report = m.analyze_targeted(self.app, self.mic, self.manifest)
        self.assertEqual(len(m.select_review(report, count=4)['windows']), 4)

    def test_review_invalid_count(self):
        with self.assertRaises(ValueError):
            m.select_review({'windows': []}, count=True)

    def test_review_bad_report(self):
        with self.assertRaises(ValueError):
            m.select_review({'windows': []})

    def test_invalid_sha(self):
        self.manifest['source_sha256']['application'] = 'xyz'
        with self.assertRaisesRegex(ValueError, 'SHA'):
            m._validate_manifest(self.manifest)


if __name__ == '__main__':
    unittest.main()
