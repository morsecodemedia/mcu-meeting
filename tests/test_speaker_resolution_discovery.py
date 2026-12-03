import json
import tempfile
import unittest
from pathlib import Path
from processing.speaker_resolution_identity import resolution_identity
from processing.speaker_resolution_publisher import publish_resolution
from processing.speaker_resolution_discovery import discover_resolutions, verify_resolution
from test_speaker_resolution_identity import SID, SHA, MAP
from test_speaker_resolution_publisher import payload

class DiscoveryTests(unittest.TestCase):
    def test_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(discover_resolutions(tmp), [])

    def test_staging_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp)/'processing'/'speaker_resolution'
            parent.mkdir(parents=True)
            (parent/'.resolution-staging-old').mkdir()
            self.assertEqual(discover_resolutions(tmp)[0]['classification'], 'incomplete_staging')

    def test_verified_and_tampered(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = publish_resolution(tmp, resolution_identity(SID, SHA, SHA, SHA, SHA, MAP), payload())
            path = Path(result['path'])
            self.assertEqual(verify_resolution(path, result['fingerprint'])['classification'], 'verified_complete')
            (path/'resolved_transcript.json').write_text('{}')
            self.assertEqual(discover_resolutions(tmp)[0]['classification'], 'corrupt_publication')

    def test_extra_file_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = publish_resolution(tmp, resolution_identity(SID, SHA, SHA, SHA, SHA, MAP), payload())
            (Path(result['path'])/'extra').write_text('oops')
            with self.assertRaises(ValueError):
                verify_resolution(result['path'], result['fingerprint'])

    def test_symlink_entry_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = publish_resolution(tmp, resolution_identity(SID, SHA, SHA, SHA, SHA, MAP), payload())
            path = Path(result['path'])
            (path/'provenance.json').unlink()
            (path/'provenance.json').symlink_to(path/'resolved_transcript.json')
            with self.assertRaises(OSError):
                verify_resolution(path, result['fingerprint'])
