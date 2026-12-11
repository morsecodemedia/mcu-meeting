"""Coordinator integration coverage for optional sample-timing diagnostics."""
import json
import tempfile
import unittest
import wave
from pathlib import Path

from session import manager
from session.dual_recording import record_dual
from session.recording import CaptureFailed

FAKE = r'''#!/usr/bin/env python3
import argparse
import json
import os
import sys
import wave

p = argparse.ArgumentParser()
if '--bundle-id' not in sys.argv:
    p.add_argument('record')
p.add_argument('--bundle-id')
p.add_argument('--output', required=True)
p.add_argument('--duration', type=float)
p.add_argument('--timing-output')
a = p.parse_args()

if os.environ.get('MCU_FAKE_FAILURE') == '1' and '--bundle-id' in sys.argv:
    sys.exit(7)

frames = 4800
with wave.open(a.output, 'wb') as wav:
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(48000)
    wav.writeframes(b'\x01\x00' * frames)

mode = os.environ.get('MCU_FAKE_TIMING', 'valid')
if a.timing_output and mode != 'missing':
    path = a.timing_output
    if mode == 'malformed':
        with open(path, 'w') as stream:
            stream.write('{invalid json')
    else:
        app = '--bundle-id' in sys.argv
        report = {
            'schema_version': 1,
            'source': 'application_audio' if app else 'microphone_audio',
            'clock_domain': 'coremedia_pts' if app else 'av_audio_sample_time',
            'timing_quality': 'observed_not_aligned',
            'callback_count': 1,
            'frame_count': frames + (1 if mode == 'mismatch' else 0),
            'invalid_timestamp_count': 0,
            'discontinuity_count': 0,
            'first_timestamp_seconds': 0.0,
            'last_timestamp_seconds': 0.1,
            'events': [],
        }
        with open(path, 'w') as stream:
            json.dump(report, stream)
'''


class DualSampleTimingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.sessions = self.root / 'sessions'
        self.app = self.root / 'app'
        self.mic = self.root / 'mic'
        for path in (self.app, self.mic):
            path.write_text(FAKE, encoding='utf-8')
            path.chmod(0o700)

    def run_case(self, mode='valid', failure=False):
        from unittest.mock import patch
        env = {'MCU_FAKE_TIMING': mode, 'MCU_FAKE_FAILURE': '1' if failure else '0'}
        with patch.dict('os.environ', env):
            return record_dual(self.sessions, 'com.google.Chrome', self.app,
                               self.mic, duration=0.2, sample_timing=True)

    def check_completed(self, result, expected):
        self.assertEqual(result['capture']['state'], 'completed')
        self.assertEqual({a['kind'] for a in result['artifacts']},
                         {'application_audio', 'microphone_audio'})
        folder = self.sessions / result['session_id']
        timing = json.loads((folder / 'events/capture-timing.json').read_text())
        for name in ('application', 'microphone'):
            self.assertEqual(timing['sample_timing'][name]['status'], expected)
        from session.recording import verify_wav
        for artifact in result['artifacts']:
            self.assertEqual(verify_wav(folder / artifact['path']), artifact['sha256'])

    def test_valid_sidecars(self):
        self.check_completed(self.run_case(), 'observed_not_aligned')

    def test_missing_sidecars(self):
        self.check_completed(self.run_case('missing'), 'unavailable')

    def test_malformed_sidecars(self):
        self.check_completed(self.run_case('malformed'), 'invalid')

    def test_mismatched_frames(self):
        self.check_completed(self.run_case('mismatch'), 'inconsistent')

    def test_capture_failure(self):
        with self.assertRaises(CaptureFailed) as caught:
            self.run_case(failure=True)
        folder = self.sessions / caught.exception.session_id
        state = manager.load(self.sessions, caught.exception.session_id)
        self.assertEqual(state['capture']['state'], 'failed')
        self.assertFalse((folder / 'events/capture-timing.json').exists())
        self.assertEqual(state['artifacts'], [])


if __name__ == '__main__':
    unittest.main()
