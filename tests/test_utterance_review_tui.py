"""Tests for UI-independent TUI adapter helpers (Textual not required)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from processing.utterance_review_tui import export_exclusive, load_review_inputs
from processing.utterance_review_playback import pcm_wav_bytes, LocalPlayback


class TUIAdapterTests(unittest.TestCase):
    def test_exclusive_export_and_permissions(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / 'review.json'
            export_exclusive(target, {'decisions': [], 'schema_version': 1})
            self.assertEqual(json.loads(target.read_text())['decisions'], [])
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(FileExistsError):
                export_exclusive(target, {})

    def test_invalid_export_not_written(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / 'review.json'
            with self.assertRaises(ValueError):
                export_exclusive(target, {'bad': float('nan')})
            self.assertFalse(target.exists())

    def test_pcm_wrapper(self):
        import io
        import wave
        clip = {'channels': 1, 'sample_width_bytes': 2, 'sample_rate': 8000,
                'start_frame': 0, 'end_frame': 8, 'pcm_bytes': b'\0\0' * 8}
        with wave.open(io.BytesIO(pcm_wav_bytes(clip)), 'rb') as wav:
            self.assertEqual(wav.getframerate(), 8000)
            self.assertEqual(wav.readframes(8), clip['pcm_bytes'])

    def test_bad_pcm_rejected(self):
        with self.assertRaises(ValueError):
            pcm_wav_bytes({'channels': 2, 'sample_width_bytes': 2, 'sample_rate': 8000,
                           'start_frame': 0, 'end_frame': 1, 'pcm_bytes': b'\0\0'})

    def test_missing_mpv(self):
        with patch('processing.utterance_review_playback.shutil.which', return_value=None):
            with self.assertRaises(RuntimeError):
                LocalPlayback().play('/tmp', 'application', 0, 1)

    def test_review_scope_and_observations(self):
        sid = '05fda6fe-706c-4e3a-a021-5dccb97bf8f5'
        with tempfile.TemporaryDirectory() as root:
            obs = Path(root) / 'obs.json'
            obs.write_text(json.dumps({'session_id': sid, 'observations': [
                {'interval_seconds': [1, 2], 'finding': 'overlap'}]}))
            with patch('processing.utterance_review_tui.load_verified_review_session', return_value={'state': {'decisions': []}}) as loader:
                result = load_review_inputs(root, sid, 'a'*64, observations_path=obs)
                self.assertEqual(result['state']['decisions'], [])
                self.assertEqual(loader.call_args.kwargs['observations'][0]['finding'], 'overlap')

    def test_observation_session_mismatch(self):
        with tempfile.TemporaryDirectory() as root:
            obs = Path(root) / 'obs.json'
            obs.write_text(json.dumps({'session_id': 'wrong', 'observations': []}))
            with self.assertRaises(ValueError):
                load_review_inputs(root, '05fda6fe-706c-4e3a-a021-5dccb97bf8f5', 'a'*64,
                                   observations_path=obs)


if __name__ == '__main__':
    unittest.main()
