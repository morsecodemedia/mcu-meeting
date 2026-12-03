import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from processing.speaker_resolution_publisher import publish_resolution
from processing.speaker_resolution_identity import resolution_identity
from test_speaker_resolution_identity import SID, SHA, MAP


def payload():
    return {'schema_version': 1, 'session_id': SID, 'identity_source': 'application_audio',
            'review_method': 'human_listening', 'resolved_segments': [
                {'segment_id': 'a', 'status': 'named_candidate', 'speaker_name': 'Example Person', 'speaker_role': 'Reviewer'}]}

class PublisherTests(unittest.TestCase):
    def test_invalid_payload_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                publish_resolution(tmp, resolution_identity(SID, SHA, SHA, SHA, SHA, MAP), {})

    def test_symlink_parent_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'processing').symlink_to(root, target_is_directory=True)
            with self.assertRaises(ValueError):
                publish_resolution(root, resolution_identity(SID, SHA, SHA, SHA, SHA, MAP), payload())

    def test_write_failure_cleans_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('processing.speaker_resolution_publisher._write', side_effect=OSError('failed')):
                with self.assertRaises(OSError):
                    publish_resolution(tmp, resolution_identity(SID, SHA, SHA, SHA, SHA, MAP), payload())
            self.assertFalse(list((Path(tmp)/'processing'/'speaker_resolution').iterdir()))

    def test_publish_no_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            identity = resolution_identity(SID, SHA, SHA, SHA, SHA, MAP)
            result = publish_resolution(tmp, identity, payload())
            self.assertTrue(Path(result['path']).is_dir())
            with self.assertRaises(FileExistsError):
                publish_resolution(tmp, identity, payload())
