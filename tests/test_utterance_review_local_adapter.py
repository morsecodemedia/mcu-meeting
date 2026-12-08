"""Bounded audio and verified loader contract tests."""
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from processing.utterance_review_local_adapter import audio_window, load_verified_review_session


class LocalAdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'audio').mkdir()
        for track in ('application', 'microphone'):
            with wave.open(str(self.root / 'audio' / (track + '.wav')), 'wb') as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(8000)
                wav.writeframes(b'\x00\x00' * 16000)

    def test_audio_read(self):
        result = audio_window(self.root, 'application', .5, 1.5)
        self.assertEqual(len(result['pcm_bytes']), 16000)
        self.assertEqual(result['sample_rate'], 8000)

    def test_both_tracks(self):
        self.assertEqual(audio_window(self.root, 'microphone', 0, 1)['end_frame'], 8000)

    def test_reject_invalid_intervals(self):
        for a, b in ((-1, 1), (1, 1), (0, 31), (0, float('nan')), (0, True), (0, 3)):
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                audio_window(self.root, 'application', a, b)

    def test_reject_track(self):
        with self.assertRaises(ValueError):
            audio_window(self.root, '../microphone', 0, 1)

    def test_symlinked_audio_rejected(self):
        (self.root / 'audio' / 'application.wav').unlink()
        (self.root / 'audio' / 'application.wav').symlink_to(self.root / 'audio' / 'microphone.wav')
        with self.assertRaises(ValueError):
            audio_window(self.root, 'application', 0, 1)

    def test_symlinked_audio_folder_rejected(self):
        (self.root / 'audio' / 'application.wav').unlink()
        (self.root / 'audio' / 'microphone.wav').unlink()
        (self.root / 'audio').rmdir()
        other = self.root / 'other'
        other.mkdir()
        (self.root / 'audio').symlink_to(other)
        with self.assertRaises(ValueError):
            audio_window(self.root, 'application', 0, 1)

    def test_bad_format(self):
        path = self.root / 'audio' / 'application.wav'
        with wave.open(str(path), 'wb') as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(b'\x00' * 32000)
        with self.assertRaises(ValueError):
            audio_window(self.root, 'application', 0, 1)

    def test_unverified_assembly_rejected(self):
        sid = '05fda6fe-706c-4e3a-a021-5dccb97bf8f5'
        with patch('processing.utterance_review_local_adapter.discover_assemblies', return_value={'assemblies': [{'name': 'a'*64, 'classification': 'published_invalid'}]}):
            with self.assertRaises(ValueError):
                load_verified_review_session(self.root, sid, 'a'*64)

    def test_wrong_fingerprint_rejected(self):
        sid = '05fda6fe-706c-4e3a-a021-5dccb97bf8f5'
        with patch('processing.utterance_review_local_adapter.discover_assemblies', return_value={'assemblies': [{'name': 'b'*64, 'classification': 'verified_complete', 'verification_level': 'source_verified'}]}):
            with self.assertRaises(ValueError):
                load_verified_review_session(self.root, sid, 'a'*64)


if __name__ == '__main__':
    unittest.main()
