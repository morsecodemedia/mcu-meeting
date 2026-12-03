import copy
import unittest
from processing.speaker_resolution_identity import resolution_identity, resolution_fingerprint

SID = 'cd06aba3-121b-4ba1-8ae0-4ae061166320'
SHA = 'a' * 64
MAP = {'schema_version': 1, 'session_id': SID, 'source': 'application_audio',
       'review_method': 'human_listening',
       'speakers': {'SPEAKER_00': {'name': 'Example Person', 'role': 'Reviewer'}}}

class ResolutionIdentityTests(unittest.TestCase):
    def identity(self, mapping=None):
        return resolution_identity(SID, SHA, SHA, SHA, SHA, mapping or MAP)

    def test_deterministic(self):
        self.assertEqual(resolution_fingerprint(self.identity()), resolution_fingerprint(self.identity()))

    def test_changed_map_changes_fingerprint(self):
        other = copy.deepcopy(MAP)
        other['speakers']['SPEAKER_00']['name'] = 'Another Person'
        self.assertNotEqual(resolution_fingerprint(self.identity()), resolution_fingerprint(self.identity(other)))

    def test_changed_upstream_hash_changes_fingerprint(self):
        self.assertNotEqual(resolution_fingerprint(self.identity()), resolution_fingerprint(resolution_identity(SID, SHA, SHA, SHA, 'b'*64, MAP)))

    def test_duplicate_names_rejected(self):
        other = copy.deepcopy(MAP)
        other['speakers']['SPEAKER_01'] = {'name': ' example person ', 'role': 'Other'}
        with self.assertRaises(ValueError):
            self.identity(other)

    def test_invalid_hash(self):
        with self.assertRaises(ValueError):
            resolution_identity(SID, SHA, 'oops', SHA, SHA, MAP)

    def test_version_tamper_rejected(self):
        identity = self.identity()
        identity['resolver_version'] = 99
        with self.assertRaises(ValueError):
            resolution_fingerprint(identity)

    def test_invalid_evidence_level(self):
        with self.assertRaises(ValueError):
            resolution_identity(SID, SHA, SHA, SHA, SHA, MAP, evidence_level='invented')
