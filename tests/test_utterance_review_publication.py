"""10F.7C.3 publication unit tests (run in MCU repository)."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_review_service import prepare_review_session, export_review_draft, set_review_decision
from processing.utterance_review_identity import utterance_review_identity, utterance_review_fingerprint
from processing.utterance_review_publisher import publish_utterance_review
from processing.utterance_review_discovery import verify_utterance_review, discover_utterance_reviews
from processing.utterance_review_finalization import finalize_utterance_review
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes

SID = '05fda6fe-706c-4e3a-a021-5dccb97bf8f5'
FP = 'a' * 64

def fixture():
    segments = [
        {'id': 'application_audio:000000:0', 'source': 'application_audio', 'start_seconds': 1., 'end_seconds': 4., 'text': 'We should deploy'},
        {'id': 'microphone_audio:000000:0', 'source': 'microphone_audio', 'start_seconds': 2., 'end_seconds': 5., 'text': 'We should not deploy'},
    ]
    manifest = build_review_manifest(FP, segments)
    state = prepare_review_session(manifest, segments)
    review = export_review_draft(state, manifest, segments)
    return segments, manifest, state, review

class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.session = Path(self.tmp.name) / SID
        self.session.mkdir()
        self.segments, self.manifest, self.state, self.review = fixture()
        self.transcript = {'segments': self.segments, 'segment_count': len(self.segments)}
        self.transcript_path = self.session / 'transcript.json'
        self.transcript_path.write_bytes(canonical_bytes(self.transcript) + b'\n')
        self.identity = utterance_review_identity(SID, FP,
            digest_bytes(self.transcript_path.read_bytes()),
            digest_bytes(canonical_bytes(self.manifest) + b'\n'),
            digest_bytes(canonical_bytes(self.review) + b'\n'))

    def test_identity_deterministic(self):
        self.assertEqual(utterance_review_fingerprint(self.identity), utterance_review_fingerprint(copy.deepcopy(self.identity)))

    def test_bad_identity(self):
        bad = dict(self.identity, review_sha256='bad')
        with self.assertRaises(ValueError):
            utterance_review_fingerprint(bad)

    def test_roundtrip_and_source_verification(self):
        published = publish_utterance_review(self.session, self.identity, self.review)
        result = verify_utterance_review(published['path'], published['fingerprint'], transcript_path=self.transcript_path)
        self.assertEqual(result['verification_level'], 'source_verified')
        self.assertEqual(result['decision_count'], 0)
        self.assertEqual(discover_utterance_reviews(self.session)[0]['classification'], 'verified_complete')

    def test_no_replace(self):
        publish_utterance_review(self.session, self.identity, self.review)
        with self.assertRaises(FileExistsError):
            publish_utterance_review(self.session, self.identity, self.review)

    def test_corrupt_publication_detected(self):
        p = publish_utterance_review(self.session, self.identity, self.review)
        (Path(p['path']) / 'review.json').write_text('{}\n')
        with self.assertRaises(ValueError):
            verify_utterance_review(p['path'], p['fingerprint'])

    def test_source_mismatch(self):
        p = publish_utterance_review(self.session, self.identity, self.review)
        self.transcript_path.write_text('{}\n')
        with self.assertRaises(ValueError):
            verify_utterance_review(p['path'], p['fingerprint'], transcript_path=self.transcript_path)

    def test_symlinked_parent(self):
        (self.session / 'processing').symlink_to(self.tmp.name)
        with self.assertRaises(ValueError):
            publish_utterance_review(self.session, self.identity, self.review)

    def test_revised_review_new_fingerprint(self):
        candidate = self.manifest['windows'][0]['candidates'][0]
        changed = set_review_decision(self.state, self.manifest, self.segments, candidate['candidate_id'], 'same_spoken_event')
        new_review = export_review_draft(changed, self.manifest, self.segments)
        new_identity = utterance_review_identity(SID, FP, self.identity['transcript_sha256'],
            self.identity['candidate_manifest_sha256'], digest_bytes(canonical_bytes(new_review) + b'\n'))
        self.assertNotEqual(utterance_review_fingerprint(self.identity), utterance_review_fingerprint(new_identity))

    def test_explicit_confirmation(self):
        with self.assertRaises(ValueError):
            finalize_utterance_review(self.tmp.name, SID, FP, self.review)

    def test_finalization_reuse(self):
        loaded = {'manifest': self.manifest, 'segments': self.segments, 'state': self.state}
        real = self.session / 'processing' / 'assembly' / FP
        real.mkdir(parents=True)
        (real / 'transcript.json').write_bytes(self.transcript_path.read_bytes())
        with patch('processing.utterance_review_finalization.load_verified_review_session', return_value=loaded):
            first = finalize_utterance_review(self.tmp.name, SID, FP, self.review, confirm=True)
            second = finalize_utterance_review(self.tmp.name, SID, FP, self.review, confirm=True)
        self.assertEqual(first['action'], 'published')
        self.assertEqual(second['action'], 'reused')
        self.assertEqual(first['fingerprint'], second['fingerprint'])

if __name__ == '__main__':
    unittest.main()
