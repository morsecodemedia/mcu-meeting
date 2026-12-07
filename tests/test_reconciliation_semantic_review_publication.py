"""Focused immutable publication tests; no meeting recordings required."""
import copy
import json
import tempfile
import unittest
import uuid
from pathlib import Path

from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.reconciliation_semantic_review_identity import (
    semantic_review_identity, semantic_review_fingerprint,
)
from processing.reconciliation_semantic_review_publisher import publish_semantic_review
from processing.reconciliation_semantic_review_discovery import (
    verify_semantic_review, discover_semantic_reviews,
)

FP = 'a' * 64


def fixture():
    review = {
        'schema_version': 1, 'assembly_fingerprint': FP,
        'candidate_identity_version': 1, 'scoring_algorithm_version': 1,
        'candidate_count': 1, 'contextual_counts': {
            'potential_meaning_conflict': 0, 'insufficient_alignment': 0,
            'unmatched_context_difference': 1, 'shared_phrase_consistent': 0},
        'priority_policy': 'lexical_review_priority_v1',
        'records': [{
            'candidate_id': 'b' * 64, 'window_index': 0,
            'application_segment_id': 'application_audio:000000:0',
            'microphone_segment_id': 'microphone_audio:000000:0',
            'original_classification': 'partial_duplicate_candidate',
            'review_priority': 3, 'contextual_classification': 'unmatched_context_difference',
            'semantic_evidence': {'classification': 'unmatched_context_difference'},
        }],
        'limitations': 'Diagnostic only',
    }
    sid = str(uuid.uuid4())
    identity = semantic_review_identity(sid, FP, 'c' * 64, 'd' * 64,
                                        digest_bytes(canonical_bytes(review) + b'\n'))
    return identity, review


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.identity, self.review = fixture()
        self.session = Path(self.temp.name) / self.identity['session_id']
        self.session.mkdir()

    def publish(self):
        return publish_semantic_review(self.session, self.identity, self.review)

    def test_fingerprint_determinism(self):
        self.assertEqual(semantic_review_fingerprint(self.identity), semantic_review_fingerprint(copy.deepcopy(self.identity)))

    def test_bad_hash_rejected(self):
        bad = dict(self.identity, transcript_sha256='xyz')
        with self.assertRaises(ValueError):
            semantic_review_fingerprint(bad)

    def test_roundtrip_and_discovery(self):
        result = self.publish()
        self.assertEqual(verify_semantic_review(result['path'], result['fingerprint'])['verification_level'], 'publication_verified')
        self.assertEqual(discover_semantic_reviews(self.session)[0]['classification'], 'verified_complete')

    def test_no_replace(self):
        self.publish()
        with self.assertRaises(FileExistsError):
            self.publish()

    def test_review_tamper_rejected(self):
        self.review['records'][0]['review_priority'] = 1
        with self.assertRaises(ValueError):
            self.publish()

    def test_changed_review_hash_rejected(self):
        self.review['limitations'] = 'Changed'
        with self.assertRaises(ValueError):
            self.publish()

    def test_symlink_parent_rejected(self):
        (self.session / 'processing').symlink_to(self.temp.name)
        with self.assertRaises(ValueError):
            self.publish()

    def test_extra_file_detected(self):
        result = self.publish()
        (Path(result['path']) / 'extra.txt').write_text('x')
        with self.assertRaises(ValueError):
            verify_semantic_review(result['path'], result['fingerprint'])

    def test_corrupt_payload_detected(self):
        result = self.publish()
        (Path(result['path']) / 'review.json').write_text('{}\n')
        self.assertEqual(discover_semantic_reviews(self.session)[0]['classification'], 'corrupt_publication')

    def test_staging_preserved(self):
        parent = self.session / 'processing' / 'reconciliation_semantic_review'
        parent.mkdir(parents=True)
        (parent / '.semantic-review-staging-test').mkdir()
        self.assertEqual(discover_semantic_reviews(self.session)[0]['classification'], 'incomplete_staging')

    def test_empty_discovery(self):
        self.assertEqual(discover_semantic_reviews(self.session), [])

    def test_source_paths_required_together(self):
        result = self.publish()
        with self.assertRaises(ValueError):
            verify_semantic_review(result['path'], result['fingerprint'], source_paths={'transcript': 'x'})


if __name__ == '__main__':
    unittest.main()
