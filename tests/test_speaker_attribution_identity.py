import unittest
from processing.speaker_attribution import AttributionThresholds
from processing.speaker_attribution_identity import attribution_identity, attribution_fingerprint

SID='05fda6fe-706c-4e3a-a021-5dccb97bf8f5'

def identity(**kw):
    args=dict(session_id=SID, assembly_fingerprint='a'*64, transcript_sha256='b'*64,
              diarization_sha256='c'*64, audio_sha256='d'*64,
              reviewed_clusters=['SPEAKER_03','SPEAKER_01'], mixed_clusters=['SPEAKER_00'])
    args.update(kw)
    return attribution_identity(**args)

class IdentityTests(unittest.TestCase):
    def test_deterministic(self):
        self.assertEqual(attribution_fingerprint(identity()), attribution_fingerprint(identity(reviewed_clusters=['SPEAKER_01','SPEAKER_03'])))
    def test_changes_hash(self):
        base=attribution_fingerprint(identity())
        for updated in (identity(audio_sha256='e'*64), identity(thresholds=AttributionThresholds(min_coverage=.7)), identity(mixed_clusters=[])):
            self.assertNotEqual(base, attribution_fingerprint(updated))
    def test_invalid_digest(self):
        with self.assertRaises(ValueError): identity(audio_sha256='bad')
    def test_overlap_review(self):
        with self.assertRaises(ValueError): identity(mixed_clusters=['SPEAKER_01'])
    def test_legacy_cannot_claim_model(self):
        with self.assertRaises(ValueError): identity(model_provenance={'model_id':'fake'})
    def test_verified_requires_model(self):
        with self.assertRaises(ValueError): identity(evidence_level='verified_inference')
    def test_reject_noncanonical(self):
        value=identity(); value['reviewed_clusters'].reverse()
        with self.assertRaises(ValueError): attribution_fingerprint(value)
