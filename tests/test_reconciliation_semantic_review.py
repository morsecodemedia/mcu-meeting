"""Contract tests for 1.7B.10F.3 candidate-manifest enrichment."""
import copy
import json
import unittest
from unittest.mock import patch

from processing.reconciliation_semantic_review import build_semantic_review

FP = 'a' * 64


def fixture():
    segments = [
        {'id': 'application_audio:000000:0', 'source': 'application_audio', 'start_seconds': 0.0, 'end_seconds': 5.0, 'text': 'We should deploy the website today'},
        {'id': 'microphone_audio:000000:0', 'source': 'microphone_audio', 'start_seconds': 0.0, 'end_seconds': 5.0, 'text': 'We should not deploy the website today'},
        {'id': 'application_audio:000000:1', 'source': 'application_audio', 'start_seconds': 6.0, 'end_seconds': 10.0, 'text': 'The team reviewed the new deployment plan'},
        {'id': 'microphone_audio:000000:1', 'source': 'microphone_audio', 'start_seconds': 6.0, 'end_seconds': 10.0, 'text': 'The team reviewed the new deployment plan before Friday'},
    ]
    from processing.reconciliation_review_manifest import build_review_manifest
    return build_review_manifest(FP, segments), segments


class SemanticReviewTests(unittest.TestCase):
    def test_full_integration(self):
        manifest, segments = fixture()
        result = build_semantic_review(manifest, segments)
        self.assertEqual(result['candidate_count'], 2)
        self.assertEqual(result['records'][0]['contextual_classification'], 'potential_meaning_conflict')
        self.assertEqual(result['records'][1]['contextual_classification'], 'unmatched_context_difference')
        self.assertEqual([x['review_priority'] for x in result['records']], [1, 3])
        self.assertEqual(result['assembly_fingerprint'], FP)
        self.assertEqual({r['candidate_id'] for r in result['records']}, {c['candidate_id'] for w in manifest['windows'] for c in w['candidates']})
        self.assertTrue(all('duplicate_verdict' not in x for x in result['records']))

    def test_determinism_immutability_and_json(self):
        manifest, segments = fixture()
        before = copy.deepcopy((manifest, segments))
        a = build_semantic_review(manifest, segments)
        self.assertEqual(a, build_semantic_review(manifest, segments))
        self.assertEqual((manifest, segments), before)
        json.dumps(a, allow_nan=False)

    def test_reordered_segments_deterministic(self):
        manifest, segments = fixture()
        self.assertEqual(build_semantic_review(manifest, segments), build_semantic_review(manifest, list(reversed(segments))))

    def test_invalid_input(self):
        manifest, segments = fixture()
        for m, s in [(None, segments), (manifest, None), ({}, segments), (manifest, {})]:
            with self.subTest(m=m, s=type(s)):
                with self.assertRaises(ValueError):
                    build_semantic_review(m, s)

    def test_manifest_tampering(self):
        manifest, segments = fixture()
        changes = [
            ('candidate_id', 'f' * 64),
            ('classification', 'temporal_overlap_only'),
            ('application_segment_id', 'application_audio:000000:99'),
            ('overlap_start_us', 1000000),
            ('sequence_similarity', 0.0),
        ]
        for field, value in changes:
            with self.subTest(field=field):
                modified = copy.deepcopy(manifest)
                modified['windows'][0]['candidates'][0][field] = value
                with self.assertRaises(ValueError):
                    build_semantic_review(modified, segments)

    def test_missing_or_extra_candidate(self):
        manifest, segments = fixture()
        for operation in ('missing', 'extra'):
            modified = copy.deepcopy(manifest)
            candidates = modified['windows'][0]['candidates']
            if operation == 'missing':
                candidates.pop()
            else:
                candidates.append(copy.deepcopy(candidates[0]))
            with self.assertRaises(ValueError):
                build_semantic_review(modified, segments)

    def test_changed_text_and_time(self):
        manifest, segments = fixture()
        changed = copy.deepcopy(segments)
        changed[0]['text'] = 'Different wording entirely'
        # Candidate identity excludes text, but manifest scoring depends on it.
        # A stale manifest must be rejected when its scores no longer match.
        from processing.reconciliation_review_manifest import build_review_manifest

        a = build_semantic_review(manifest, segments)

        with self.assertRaises(ValueError):
            build_semantic_review(manifest, changed)

        rebuilt = build_review_manifest(FP, changed)
        b = build_semantic_review(rebuilt, changed)

        self.assertNotEqual(
            a['records'][0]['semantic_evidence'],
            b['records'][0]['semantic_evidence'],
        )
        changed = copy.deepcopy(segments)
        changed[0]['end_seconds'] = 4.0
        with self.assertRaises(ValueError):
            build_semantic_review(manifest, changed)

    def test_invalid_context_status_rejected(self):
        manifest, segments = fixture()
        with patch('processing.reconciliation_semantic_review.evaluate_context_evidence', return_value={'classification': 'invented'}):
            with self.assertRaises(ValueError):
                build_semantic_review(manifest, segments)

    def test_no_candidates(self):
        from processing.reconciliation_review_manifest import build_review_manifest
        segments = [{'id': 'application_audio:000000:0', 'source': 'application_audio', 'start_seconds': 0, 'end_seconds': 2, 'text': 'hello world'}]
        manifest = build_review_manifest(FP, segments)
        result = build_semantic_review(manifest, segments)
        self.assertEqual(result['candidate_count'], 0)
        self.assertEqual(result['records'], [])


if __name__ == '__main__':
    unittest.main()
