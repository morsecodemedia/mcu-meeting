"""Bounded, read-only cross-source utterance correspondence evidence (10F.7A).

No diarization, speaker matching, acoustic inference, or duplicate verdict.
"""
from __future__ import annotations

import math
import re
from collections.abc import Mapping

from processing.reconciliation_candidate_identity import candidate_identity

_SHA = re.compile(r"[0-9a-f]{64}\Z")
_STATUSES = frozenset({'candidate', 'ambiguous', 'unresolved', 'invalid'})
_DECISIONS = {
    'same_spoken_event': 'same_utterance_candidate',
    'distinct_spoken_events': 'different_utterance_evidence',
}


def _interval(row):
    if not isinstance(row, Mapping):
        raise ValueError('Invalid segment')
    start, end = row.get('start_seconds'), row.get('end_seconds')
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in (start, end)) or start < 0 or end <= start:
        raise ValueError('Invalid segment interval')
    return start, end


def _attribution(value, segment):
    if value is None:
        return {'status': 'not_supplied', 'speaker': None, 'simultaneous_speech_seconds': None,
                'mixed_overlap_seconds': None}
    if not isinstance(value, Mapping) or value.get('segment_id') != segment['id'] or value.get('source') != segment['source']:
        raise ValueError('Attribution identity mismatch')
    if (value.get('start_seconds'), value.get('end_seconds')) != _interval(segment):
        raise ValueError('Attribution timing mismatch')
    status = value.get('status')
    if status not in _STATUSES:
        raise ValueError('Invalid attribution status')
    speaker = value.get('speaker')
    if status == 'candidate':
        if not isinstance(speaker, str) or not speaker:
            raise ValueError('Missing candidate speaker')
    elif speaker is not None:
        raise ValueError('Non-candidate speaker must be null')
    for key in ('coverage', 'dominance', 'simultaneous_speech_seconds', 'mixed_overlap_seconds'):
        v = value.get(key)
        if type(v) not in (int, float) or not math.isfinite(v) or v < 0:
            raise ValueError('Invalid attribution metric')
        if key in ('coverage', 'dominance') and v > 1:
            raise ValueError('Invalid attribution ratio')
    if any(value[k] > segment['end_seconds'] - segment['start_seconds'] + 1e-6
           for k in ('simultaneous_speech_seconds', 'mixed_overlap_seconds')):
        raise ValueError('Attribution overlap exceeds segment')
    return {'status': status, 'speaker': speaker,
            'coverage': value['coverage'], 'dominance': value['dominance'],
            'simultaneous_speech_seconds': value['simultaneous_speech_seconds'],
            'mixed_overlap_seconds': value['mixed_overlap_seconds']}


def evaluate_utterance_correspondence(candidate, application_segment, microphone_segment, *,
                                       assembly_fingerprint, application_attribution=None,
                                       microphone_attribution=None, human_review=None):
    """Evaluate one manifest candidate, with optional explicit human correspondence review.

    Human review is evidence of a reviewer judgement, not acoustic verification.
    All source-scoped speaker IDs are deliberately kept separate.
    """
    if not isinstance(candidate, Mapping) or not isinstance(assembly_fingerprint, str) or not _SHA.fullmatch(assembly_fingerprint):
        raise ValueError('Invalid candidate or assembly fingerprint')
    if not isinstance(application_segment, Mapping) or not isinstance(microphone_segment, Mapping):
        raise ValueError('Invalid segment')
    app, mic = application_segment, microphone_segment
    if app.get('source') != 'application_audio' or mic.get('source') != 'microphone_audio':
        raise ValueError('Incorrect segment sources')
    if app.get('id') != candidate.get('application_segment_id') or mic.get('id') != candidate.get('microphone_segment_id'):
        raise ValueError('Candidate segment mismatch')
    if not isinstance(app.get('text'), str) or not isinstance(mic.get('text'), str):
        raise ValueError('Invalid segment text')
    a0, a1 = _interval(app)
    m0, m1 = _interval(mic)
    overlap0, overlap1 = max(a0, m0), min(a1, m1)
    if overlap1 <= overlap0:
        raise ValueError('Candidate has no overlap')
    from processing.reconciliation_windows import _us
    start_us, end_us = _us(overlap0), _us(overlap1)
    if (candidate.get('overlap_start_us'), candidate.get('overlap_end_us')) != (start_us, end_us):
        raise ValueError('Candidate overlap mismatch')
    if candidate.get('candidate_id') != candidate_identity(assembly_fingerprint, candidate):
        raise ValueError('Candidate identity mismatch')
    app_attr = _attribution(application_attribution, app)
    mic_attr = _attribution(microphone_attribution, mic)
    status = 'insufficient_correspondence_evidence'
    basis = 'no_explicit_correspondence_review'
    review_details = None
    if human_review is not None:
        if not isinstance(human_review, Mapping) or set(human_review) != {
            'candidate_id', 'application_segment_id', 'microphone_segment_id',
            'overlap_start_us', 'overlap_end_us', 'method', 'decision'
        }:
            raise ValueError('Invalid human review')
        for field in ('candidate_id', 'application_segment_id', 'microphone_segment_id',
                      'overlap_start_us', 'overlap_end_us'):
            if human_review[field] != candidate[field]:
                raise ValueError('Human review candidate binding mismatch')
        if human_review['method'] != 'human_listening' or human_review['decision'] not in _DECISIONS:
            raise ValueError('Unsupported human review evidence')
        status = _DECISIONS[human_review['decision']]
        basis = 'explicit_human_listening_review'
        review_details = {'method': 'human_listening', 'decision': human_review['decision']}
    return {
        'schema_version': 1, 'assembly_fingerprint': assembly_fingerprint,
        'candidate_id': candidate['candidate_id'],
        'application_segment_id': app['id'], 'microphone_segment_id': mic['id'],
        'overlap_start_us': start_us, 'overlap_end_us': end_us,
        'classification': status, 'basis': basis, 'human_review': review_details,
        'attribution_evidence': {'application_audio': app_attr, 'microphone_audio': mic_attr},
        'limitations': ('Reviewer judgement is not verified acoustic identity. '
                        'Timing, lexical similarity, and source-scoped speaker IDs never independently '
                        'establish utterance correspondence. No transcript edits or duplicate verdict.'),
    }
