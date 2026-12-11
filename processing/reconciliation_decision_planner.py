"""Read-only, source-bound human-review reconciliation planning. No transcript edits."""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from processing.reconciliation_review_manifest import build_review_manifest
from processing.reconciliation_semantic_review import build_semantic_review
from processing.utterance_review_service import prepare_review_session, set_review_decision, export_review_draft
from processing.utterance_review_discovery import verify_utterance_review
from processing.utterance_review_local_adapter import load_verified_review_session
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.speaker_attribution_discovery import _read_regular_json

POLICY = 'human_review_reconciliation_plan_v1'


def build_reconciliation_plan(manifest, segments, semantic_review, human_review, *,
                              publication_fingerprint, publication_identity):
    """Build a deterministic diagnostic plan from independently verified inputs.

    Caller MUST source-verify the immutable publication and assembly first.
    This pure function additionally checks consistency but not authenticity.
    """
    if not isinstance(manifest, dict) or not isinstance(segments, list):
        raise ValueError('Invalid manifest or segments')
    fp = manifest.get('assembly_fingerprint')
    if manifest != build_review_manifest(fp, segments):
        raise ValueError('Stale candidate manifest')
    if semantic_review != build_semantic_review(manifest, segments):
        raise ValueError('Stale semantic review')
    if not isinstance(human_review, dict) or not isinstance(publication_identity, dict):
        raise ValueError('Invalid review publication')
    from processing.utterance_review_identity import utterance_review_fingerprint
    if utterance_review_fingerprint(publication_identity) != publication_fingerprint:
        raise ValueError('Publication identity mismatch')
    if publication_identity['assembly_fingerprint'] != fp:
        raise ValueError('Assembly identity mismatch')
    if digest_bytes(canonical_bytes(manifest) + b'\n') != publication_identity['candidate_manifest_sha256']:
        raise ValueError('Candidate manifest hash mismatch')
    if digest_bytes(canonical_bytes(human_review) + b'\n') != publication_identity['review_sha256']:
        raise ValueError('Review payload hash mismatch')
    state = prepare_review_session(manifest, segments,
        observations=human_review.get('observations'),
        candidate_ids=human_review.get('selected_candidate_ids'))
    for d in human_review.get('decisions', []):
        if not isinstance(d, dict) or 'candidate_id' not in d or 'decision' not in d:
            raise ValueError('Invalid human decision')
        state = set_review_decision(state, manifest, segments, d['candidate_id'], d['decision'])
    if export_review_draft(state, manifest, segments) != human_review:
        raise ValueError('Human review reconstruction mismatch')
    candidates = {c['candidate_id']: c for w in manifest['windows'] for c in w['candidates']}
    semantics = {r['candidate_id']: r for r in semantic_review['records']}
    if len(candidates) != manifest['candidate_count'] or set(semantics) != set(candidates):
        raise ValueError('Candidate evidence mismatch')
    decisions = {d['candidate_id']: d['decision'] for d in human_review['decisions']}
    selected = set(human_review['selected_candidate_ids'])
    # Conflict graph covers the entire manifest, including unreviewed edges.
    adjacency = defaultdict(set)
    for cid, c in candidates.items():
        for field in ('application_segment_id', 'microphone_segment_id'):
            adjacency[c[field]].add(cid)
    records = []
    counts = Counter()
    for cid, c in sorted(candidates.items()):
        decision = decisions.get(cid)
        if decision == 'same_spoken_event':
            disposition = 'duplicate_resolution_consideration'
        elif decision == 'distinct_spoken_events':
            disposition = 'preserve_both'
        else:
            disposition = 'requires_review'
        related = sorted((adjacency[c['application_segment_id']] |
                          adjacency[c['microphone_segment_id']]) - {cid})
        # Shared segments block independent duplicate-resolution operations.
        conflict = bool(related)
        counts[disposition] += 1
        records.append({
            'candidate_id': cid,
            'application_segment_id': c['application_segment_id'],
            'microphone_segment_id': c['microphone_segment_id'],
            'original_classification': c['classification'],
            'semantic_classification': semantics[cid]['contextual_classification'],
            'human_decision': decision,
            'review_scope': 'selected' if cid in selected else 'not_selected',
            'disposition': disposition,
            'shared_segment_candidate_ids': related,
            'independent_resolution_blocked': conflict or disposition != 'duplicate_resolution_consideration',
            'reason': ('explicit_human_listening_review' if decision else
                       'no_candidate_level_human_decision'),
        })
    return {
        'schema_version': 1, 'policy': POLICY,
        'assembly_fingerprint': fp,
        'publication_fingerprint': publication_fingerprint,
        'source_transcript_sha256': publication_identity['transcript_sha256'],
        'candidate_manifest_sha256': publication_identity['candidate_manifest_sha256'],
        'human_review_sha256': publication_identity['review_sha256'],
        'candidate_count': len(records),
        'selected_count': len(selected), 'decision_count': len(decisions),
        'disposition_counts': {key: counts[key] for key in (
            'duplicate_resolution_consideration', 'preserve_both', 'requires_review')},
        'shared_segment_candidate_count': sum(bool(r['shared_segment_candidate_ids']) for r in records),
        'records': records,
        'limitations': ('Read-only planning, not an acoustic identity proof or deduplication verdict. '
                        'Shared-segment relationships block independent resolution. '
                        'No transcript mutation, automatic merge, deletion, or publication.'),
    }


def plan_verified_reconciliation(sessions_root, session_id, assembly_fingerprint,
                                 publication_fingerprint):
    """Source-verify assembly and human-review publication before planning."""
    root = Path(sessions_root).expanduser().resolve(strict=True)
    loaded = load_verified_review_session(root, session_id, assembly_fingerprint)
    folder = root / session_id
    transcript_path = (folder / 'processing' / 'assembly' /
                       assembly_fingerprint / 'transcript.json')
    pub = folder / 'processing' / 'utterance_review' / publication_fingerprint
    verification = verify_utterance_review(pub, publication_fingerprint,
                                           transcript_path=transcript_path)
    if verification.get('classification') != 'verified_complete' or verification.get('verification_level') != 'source_verified':
        raise ValueError('Review publication not source verified')
    review, _ = _read_regular_json(pub / 'review.json')
    provenance, _ = _read_regular_json(pub / 'provenance.json')
    identity = provenance['identity']
    # Recheck source bytes after verification to detect ordinary intervening changes.
    _, transcript_raw = _read_regular_json(transcript_path)
    if digest_bytes(transcript_raw) != identity['transcript_sha256']:
        raise ValueError('Transcript changed during planning')
    return build_reconciliation_plan(
        loaded['manifest'], loaded['segments'],
        build_semantic_review(loaded['manifest'], loaded['segments']), review,
        publication_fingerprint=publication_fingerprint,
        publication_identity=identity)
