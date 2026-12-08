"""10F.7B: Pure, explicit candidate-level human review binding.

Interval observations are context, never correspondence decisions.
"""
from __future__ import annotations

import math
from collections import Counter
from collections.abc import Mapping

from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_correspondence import evaluate_utterance_correspondence

_BIND_FIELDS = ('candidate_id', 'application_segment_id', 'microphone_segment_id',
                'overlap_start_us', 'overlap_end_us')
_DECISIONS = frozenset({'same_spoken_event', 'distinct_spoken_events'})


def _interval(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError('Invalid observation interval')
    a, b = value
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in (a, b)) or a < 0 or b <= a:
        raise ValueError('Invalid observation interval')
    return a, b


def build_utterance_review_bindings(manifest, segments, *, observations=None, decisions=None):
    """Return a deterministic, read-only correspondence review view.

    observations: optional list of {interval_seconds: [start, end], finding: str}.
    decisions: exact seven-field correspondence reviews accepted by 10F.7A.
    Observations never imply decisions, even when an interval covers a candidate.
    """
    if not isinstance(manifest, dict) or not isinstance(segments, list):
        raise ValueError('Invalid manifest or segments')
    fingerprint = manifest.get('assembly_fingerprint')
    if manifest != build_review_manifest(fingerprint, segments):
        raise ValueError('Candidate manifest differs from recomputed evidence')
    observations = [] if observations is None else observations
    decisions = [] if decisions is None else decisions
    if not isinstance(observations, list) or not isinstance(decisions, list):
        raise ValueError('Observations and decisions must be lists')

    normalized_observations = []
    for observation in observations:
        if not isinstance(observation, Mapping) or set(observation) != {'interval_seconds', 'finding'}:
            raise ValueError('Invalid interval observation')
        a, b = _interval(observation['interval_seconds'])
        finding = observation['finding']
        if not isinstance(finding, str) or not finding.strip() or len(finding) > 256:
            raise ValueError('Invalid observation finding')
        normalized_observations.append({'interval_seconds': [a, b], 'finding': finding})
    normalized_observations.sort(key=lambda x: (x['interval_seconds'], x['finding']))
    if any(a == b for a, b in zip(normalized_observations, normalized_observations[1:])):
        raise ValueError('Duplicate interval observation')

    candidates = {}
    for window in manifest['windows']:
        for candidate in window['candidates']:
            cid = candidate['candidate_id']
            if cid in candidates:
                raise ValueError('Duplicate manifest candidate')
            candidates[cid] = candidate
    by_segment = {s['id']: s for s in segments}
    if len(by_segment) != len(segments):
        raise ValueError('Duplicate segment ID')

    by_candidate = {}
    for decision in decisions:
        if not isinstance(decision, Mapping) or set(decision) != set(_BIND_FIELDS) | {'method', 'decision'}:
            raise ValueError('Invalid candidate decision')
        cid = decision['candidate_id']
        if cid not in candidates or cid in by_candidate:
            raise ValueError('Unknown or duplicate candidate decision')
        candidate = candidates[cid]
        if any(type(decision[key]) is not type(candidate[key]) or decision[key] != candidate[key]
               for key in _BIND_FIELDS):
            raise ValueError('Candidate decision binding mismatch')
        if decision['method'] != 'human_listening' or decision['decision'] not in _DECISIONS:
            raise ValueError('Unsupported candidate decision')
        by_candidate[cid] = dict(decision)

    records = []
    counts = Counter()
    for cid, candidate in sorted(candidates.items()):
        app = by_segment[candidate['application_segment_id']]
        mic = by_segment[candidate['microphone_segment_id']]
        evaluation = evaluate_utterance_correspondence(
            candidate, app, mic, assembly_fingerprint=fingerprint,
            human_review=by_candidate.get(cid))
        counts[evaluation['classification']] += 1
        start = candidate['overlap_start_us'] / 1_000_000
        end = candidate['overlap_end_us'] / 1_000_000
        supporting = [i for i, obs in enumerate(normalized_observations)
                      if obs['interval_seconds'][0] < end and obs['interval_seconds'][1] > start]
        records.append({'candidate_id': cid,
                        'original_classification': candidate['classification'],
                        'review_request': {key: candidate[key] for key in _BIND_FIELDS},
                        'observation_indices': supporting,
                        'correspondence': evaluation})
    return {'schema_version': 1, 'assembly_fingerprint': fingerprint,
            'candidate_count': len(records), 'decision_count': len(by_candidate),
            'classification_counts': {key: counts[key] for key in (
                'same_utterance_candidate', 'different_utterance_evidence',
                'insufficient_correspondence_evidence')},
            'observations': normalized_observations, 'records': records,
            'limitations': 'Interval observations do not establish candidate correspondence; reviewer judgements are not acoustic proof. No source modification or duplicate verdict.'}
