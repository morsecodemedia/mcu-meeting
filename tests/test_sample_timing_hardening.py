import json
import tempfile
import unittest
import wave
from pathlib import Path
from session.sample_timing import inspect_sidecar


class TimingHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'events').mkdir()
        (self.root / 'audio').mkdir()
        self.sidecar = self.root / 'events' / 'application-sample-timing.json'
        self.wav = self.root / 'audio' / 'application.wav'
        with wave.open(str(self.wav), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
            w.writeframes(b'\x00\x00' * 100)
        self.data = dict(schema_version=1, source='application_audio', clock_domain='coremedia_pts',
                         timing_quality='observed_not_aligned', callback_count=1, frame_count=100,
                         invalid_timestamp_count=0, discontinuity_count=0, events=[],
                         first_timestamp_seconds=1.0, last_timestamp_seconds=1.0)

    def write(self):
        self.sidecar.write_text(json.dumps(self.data), encoding='utf-8')

    def inspect(self):
        return inspect_sidecar(self.sidecar, 'application_audio', wav_path=self.wav)['status']

    def test_missing(self):
        self.assertEqual(self.inspect(), 'unavailable')

    def test_valid(self):
        self.write()
        self.assertEqual(self.inspect(), 'observed_not_aligned')

    def test_mismatched_frames(self):
        self.data['frame_count'] = 99; self.write()
        self.assertEqual(self.inspect(), 'inconsistent')

    def test_malformed(self):
        self.sidecar.write_text('{')
        self.assertEqual(self.inspect(), 'invalid')

    def test_wrong_source(self):
        self.data['source'] = 'microphone_audio'; self.write()
        self.assertEqual(self.inspect(), 'invalid')

    def test_symlink(self):
        self.sidecar.symlink_to(self.wav)
        self.assertEqual(self.inspect(), 'invalid')

    def test_reversed_time(self):
        self.data['last_timestamp_seconds'] = 0.5; self.write()
        self.assertEqual(self.inspect(), 'invalid')

    def test_boolean_count(self):
        self.data['frame_count'] = True; self.write()
        self.assertEqual(self.inspect(), 'invalid')

    def test_legacy_no_wav_binding(self):
        self.write()
        self.assertEqual(inspect_sidecar(self.sidecar, 'application_audio')['status'], 'observed_not_aligned')

if __name__ == '__main__':
    unittest.main()
