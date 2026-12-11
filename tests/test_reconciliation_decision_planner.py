"""Deterministic, read-only reconciliation planning contract tests."""
import copy
import json
import unittest
from unittest.mock import patch

from processing.reconciliation_review_manifest import build_review_manifest
from processing.reconciliation_semantic_review import build_semantic_review
from processing.utterance_review_service import prepare_review_session, set_review_decision, export_review_draft
from processing.utterance_review_identity import utterance_review_identity, utterance_review_fingerprint
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.reconciliation_decision_planner import build_reconciliation_plan, plan_verified_reconciliation

SID = '05fda6fe-706c-4e3a-a021-5dccb97bf8f5'
FP = 'a' * 64


def fixture():
    segments = [
        {'id':'application_audio:000000:0','source':'application_audio','start_seconds':0.,'end_seconds':5.,'text':'Please deploy today'},
        {'id':'microphone_audio:000000:0','source':'microphone_audio','start_seconds':0.,'end_seconds':5.,'text':'Please deploy today'},
        {'id':'application_audio:000000:1','source':'application_audio','start_seconds':6.,'end_seconds':10.,'text':'We should wait'},
        {'id':'microphone_audio:000000:1','source':'microphone_audio','start_seconds':6.,'end_seconds':10.,'text':'We should not wait'},
    ]
    manifest = build_review_manifest(FP, segments)
    semantic = build_semantic_review(manifest, segments)
    state = prepare_review_session(manifest, segments)
    ids = sorted(c['candidate_id'] for w in manifest['windows'] for c in w['candidates'])
    assert len(ids) == 2
    state = set_review_decision(state, manifest, segments, ids[0], 'same_spoken_event')
    state = set_review_decision(state, manifest, segments, ids[1], 'distinct_spoken_events')
    review = export_review_draft(state, manifest, segments)
    identity = utterance_review_identity(SID, FP, 'b'*64,
        digest_bytes(canonical_bytes(manifest)+b'\n'),
        digest_bytes(canonical_bytes(review)+b'\n'))
    return manifest, segments, semantic, review, identity


def plan(m, s, sem, review, identity):
    return build_reconciliation_plan(m, s, sem, review,
        publication_fingerprint=utterance_review_fingerprint(identity),
        publication_identity=identity)


class PlannerTests(unittest.TestCase):
    def test_decisions_and_determinism(self):
        args = fixture()
        original = copy.deepcopy(args)
        result = plan(*args)
        self.assertEqual(result['candidate_count'], 2)
        self.assertEqual(result['decision_count'], 2)
        self.assertEqual(result['disposition_counts']['preserve_both'], 1)
        self.assertEqual(result['disposition_counts']['duplicate_resolution_consideration'], 1)
        self.assertEqual(result, plan(*args))
        self.assertEqual(args, original)
        json.dumps(result, allow_nan=False)

    def test_unresolved(self):
        m, s, sem, _, _ = fixture()
        state = prepare_review_session(m, s)
        review = export_review_draft(state, m, s)
        identity = utterance_review_identity(SID, FP, 'b'*64,
            digest_bytes(canonical_bytes(m)+b'\n'), digest_bytes(canonical_bytes(review)+b'\n'))
        result = plan(m, s, sem, review, identity)
        self.assertEqual(result['disposition_counts']['requires_review'], 2)

    def test_stale_semantic_rejected(self):
        m, s, sem, review, identity = fixture()
        bad = copy.deepcopy(sem)
        bad['records'][0]['contextual_classification'] = 'shared_phrase_consistent'
        with self.assertRaises(ValueError):
            plan(m, s, bad, review, identity)

    def test_tampered_review_rejected(self):
        m, s, sem, review, identity = fixture()
        bad = copy.deepcopy(review)
        bad['decisions'][0]['decision'] = 'distinct_spoken_events'
        with self.assertRaises(ValueError):
            plan(m, s, sem, bad, identity)

    def test_stale_manifest_rejected(self):
        m, s, sem, review, identity = fixture()
        bad = copy.deepcopy(m)
        bad['candidate_count'] += 1
        with self.assertRaises(ValueError):
            plan(bad, s, sem, review, identity)

    def test_wrong_publication_fingerprint(self):
        m, s, sem, review, identity = fixture()
        with self.assertRaises(ValueError):
            build_reconciliation_plan(m, s, sem, review,
                publication_fingerprint='0'*64, publication_identity=identity)

    def test_shared_segment_blocks_independent_resolution(self):
        m, s, sem, review, identity = fixture()
        # Construct a synthetic manifest-like relationship through a mock of
        # the recomputation functions; exercise graph policy independently.
        import processing.reconciliation_decision_planner as mod
        m2 = copy.deepcopy(m)
        c0 = m2['windows'][0]['candidates'][0]
        c1 = m2['windows'][0]['candidates'][1]
        c1['microphone_segment_id'] = c0['microphone_segment_id']
        # Identity and human review are intentionally rebuilt against the mocked
        # manifest; this tests the graph, not upstream candidate authenticity.
        with patch.object(mod, 'build_review_manifest', return_value=m2), \
             patch.object(mod, 'build_semantic_review', return_value=sem), \
             patch.object(mod, 'prepare_review_session', return_value={}), \
             patch.object(mod, 'set_review_decision', return_value={}), \
             patch.object(mod, 'export_review_draft', return_value=review), \
             patch.object(mod, 'digest_bytes', side_effect=lambda b: identity['candidate_manifest_sha256'] if b == canonical_bytes(m2)+b'\n' else identity['review_sha256']):
            result = mod.build_reconciliation_plan(m2, s, sem, review,
                publication_fingerprint=utterance_review_fingerprint(identity),
                publication_identity=identity)
        self.assertEqual(result['shared_segment_candidate_count'], 2)
        self.assertTrue(all(r['independent_resolution_blocked'] for r in result['records']))


if __name__ == '__main__':
    unittest.main()
