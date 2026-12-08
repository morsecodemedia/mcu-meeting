"""Coordinator integration tests use isolated sessions, never real recordings."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from processing.reconciliation_semantic_review_coordinator import process_semantic_review

SID = '05fda6fe-706c-4e3a-a021-5dccb97bf8f5'
FP = 'a' * 64
MODULE = 'processing.reconciliation_semantic_review_coordinator'


def segments():
    return [
        {'id': 'application_audio:000000:0', 'source': 'application_audio',
         'chunk_id': 'application_audio:000000', 'segment_index': 0,
         'start_seconds': 0, 'end_seconds': 3, 'text': 'We should deploy this website today'},
        {'id': 'microphone_audio:000000:0', 'source': 'microphone_audio',
         'chunk_id': 'microphone_audio:000000', 'segment_index': 0,
         'start_seconds': 0, 'end_seconds': 3, 'text': 'We should not deploy this website today'},
    ]


class CoordinatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.session = self.root / SID
        self.assembly = self.session / 'processing' / 'assembly' / FP
        self.assembly.mkdir(parents=True)
        self.transcript = self.assembly / 'transcript.json'
        self.transcript.write_text(json.dumps({'segments': segments()}) + '\n')
        self.valid = {'assemblies': [{'name': FP, 'classification': 'verified_complete',
                                     'verification_level': 'source_verified'}]}
        self.discovery = patch(MODULE + '.discover_assemblies', return_value=self.valid)
        self.discovery.start()
        self.addCleanup(self.discovery.stop)

    def test_publish_then_reuse(self):
        first = process_semantic_review(self.root, SID, FP)
        self.assertEqual(first['action'], 'published')
        self.assertEqual(first['candidate_count'], 1)
        self.assertEqual(first['verification_level'], 'source_verified')
        second = process_semantic_review(self.root, SID, FP)
        self.assertEqual(second['action'], 'reused')
        self.assertEqual(first['fingerprint'], second['fingerprint'])

    def test_reject_unverified_assembly(self):
        with patch(MODULE + '.discover_assemblies', return_value={'assemblies': []}):
            with self.assertRaises(ValueError):
                process_semantic_review(self.root, SID, FP)

    def test_reject_changed_verification(self):
        with patch(MODULE + '.discover_assemblies', side_effect=[self.valid, {'assemblies': []}]):
            with self.assertRaises(ValueError):
                process_semantic_review(self.root, SID, FP)

    def test_reject_bad_fingerprint(self):
        with self.assertRaises(ValueError):
            process_semantic_review(self.root, SID, 'invalid')

    def test_reject_symlinked_assembly(self):
        self.assembly.rename(self.assembly.with_name('real'))
        self.assembly.symlink_to(self.assembly.with_name('real'), target_is_directory=True)
        with self.assertRaises(ValueError):
            process_semantic_review(self.root, SID, FP)

    def test_corrupt_existing_publication_not_replaced(self):
        first = process_semantic_review(self.root, SID, FP)
        path = Path(first['path']) / 'review.json'
        path.write_text('{}\n')
        with self.assertRaises(ValueError):
            process_semantic_review(self.root, SID, FP)
        self.assertEqual(path.read_text(), '{}\n')

    def test_reject_invalid_transcript(self):
        self.transcript.write_text(json.dumps({'segments': None}))
        with self.assertRaises(ValueError):
            process_semantic_review(self.root, SID, FP)

    def test_race_reuses_verified_winner(self):
        from processing.reconciliation_semantic_review_publisher import publish_semantic_review
        def competing(session, identity, review):
            publish_semantic_review(session, identity, review)
            raise FileExistsError('another publisher won')
        with patch(MODULE + '.publish_semantic_review', side_effect=competing):
            result = process_semantic_review(self.root, SID, FP)
        self.assertEqual(result['action'], 'reused')
        self.assertEqual(result['verification_level'], 'source_verified')


if __name__ == '__main__':
    unittest.main()
