"""10F.7C.1: headless, immutable draft application service for utterance review.

No IO, server, or automatic correspondence decisions. A trusted caller must verify
upstream assembly authenticity before supplying manifest and segments.
"""
from __future__ import annotations

from copy import deepcopy
from collections.abc import Mapping

from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_review_binding import build_utterance_review_bindings

BIND_FIELDS = ('candidate_id', 'application_segment_id', 'microphone_segment_id',
               'overlap_start_us', 'overlap_end_us')
DECISIONS = frozenset(('same_spoken_event', 'distinct_spoken_events'))


def prepare_review_session(manifest, segments, *, observations=None, candidate_ids=None):
    """Validate inputs and return a JSON-compatible immutable-in-practice draft snapshot.

    candidate_ids optionally selects a subset for navigation, but decisions are
    always validated against the complete manifest. No evidence is rewritten.
    """
    if not isinstance(manifest, dict) or not isinstance(segments, list):
        raise ValueError('Invalid manifest or segments')
    if manifest != build_review_manifest(manifest.get('assembly_fingerprint'), segments):
        raise ValueError('Stale candidate manifest')
    binding = build_utterance_review_bindings(manifest, segments, observations=observations)
    available = {r['candidate_id'] for r in binding['records']}
    if candidate_ids is None:
        selected = sorted(available)
    else:
        if not isinstance(candidate_ids, list) or any(not isinstance(x, str) for x in candidate_ids):
            raise ValueError('Invalid candidate selection')
        if len(set(candidate_ids)) != len(candidate_ids) or not set(candidate_ids) <= available:
            raise ValueError('Unknown or duplicate selected candidate')
        selected = sorted(candidate_ids)
    return {
        'schema_version': 1,
        'assembly_fingerprint': manifest['assembly_fingerprint'],
        'selected_candidate_ids': selected,
        'observations': deepcopy(binding['observations']),
        'decisions': [],
        'limitations': 'Draft state only; source verification is caller responsibility. No publication or automatic verdict.',
    }


def _validated_view(state, manifest, segments):
    if not isinstance(state, Mapping) or set(state) != {
        'schema_version', 'assembly_fingerprint', 'selected_candidate_ids',
        'observations', 'decisions', 'limitations'
    } or type(state['schema_version']) is not int or state['schema_version'] != 1:
        raise ValueError('Invalid review session state')
    if state['assembly_fingerprint'] != manifest.get('assembly_fingerprint'):
        raise ValueError('Review assembly mismatch')
    if not isinstance(state['selected_candidate_ids'], list) or not isinstance(state['decisions'], list):
        raise ValueError('Invalid review state lists')
    if state['selected_candidate_ids'] != sorted(set(state['selected_candidate_ids'])):
        raise ValueError('Noncanonical candidate selection')
    if not isinstance(state['limitations'], str) or state['limitations'] != prepare_review_session(
            manifest, segments, observations=state['observations'],
            candidate_ids=state['selected_candidate_ids'])['limitations']:
        raise ValueError('Invalid review state metadata')
    view = build_utterance_review_bindings(
        manifest, segments, observations=state['observations'], decisions=state['decisions'])
    ids = {r['candidate_id'] for r in view['records']}
    if not set(state['selected_candidate_ids']) <= ids:
        raise ValueError('Unknown selected candidate')
    if state['decisions'] != sorted(state['decisions'], key=lambda x: x['candidate_id']):
        raise ValueError('Noncanonical decision order')
    if any(d['candidate_id'] not in state['selected_candidate_ids'] for d in state['decisions']):
        raise ValueError('Decision outside selected review scope')
    return view


def list_review_candidates(state, manifest, segments, *, offset=0, limit=25):
    """Page selected candidates in stable ID order, without exposing transcript text."""
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Invalid pagination')
    view = _validated_view(state, manifest, segments)
    selected = set(state['selected_candidate_ids'])
    records = [r for r in view['records'] if r['candidate_id'] in selected]
    return {'schema_version': 1, 'total': len(records), 'offset': offset,
            'records': deepcopy(records[offset:offset + limit])}


def get_review_candidate(state, manifest, segments, candidate_id):
    """Return a single candidate with source text and timing for a local UI."""
    view = _validated_view(state, manifest, segments)
    if candidate_id not in state['selected_candidate_ids']:
        raise ValueError('Unknown or unselected candidate')
    record = next(r for r in view['records'] if r['candidate_id'] == candidate_id)
    by_id = {s['id']: s for s in segments}
    request = record['review_request']
    return {'schema_version': 1, 'candidate': deepcopy(record),
            'application_segment': deepcopy(by_id[request['application_segment_id']]),
            'microphone_segment': deepcopy(by_id[request['microphone_segment_id']]),
            'observations': [deepcopy(view['observations'][i]) for i in record['observation_indices']]}


def set_review_decision(state, manifest, segments, candidate_id, decision):
    """Return a new validated draft; None clears a decision (does not attest review)."""
    view = _validated_view(state, manifest, segments)
    if candidate_id not in state['selected_candidate_ids']:
        raise ValueError('Unknown or unselected candidate')
    if decision is not None and decision not in DECISIONS:
        raise ValueError('Unsupported decision')
    result = deepcopy(state)
    result['decisions'] = [d for d in result['decisions'] if d['candidate_id'] != candidate_id]
    if decision is not None:
        record = next(r for r in view['records'] if r['candidate_id'] == candidate_id)
        result['decisions'].append({**record['review_request'],
                                    'method': 'human_listening', 'decision': decision})
    result['decisions'].sort(key=lambda d: d['candidate_id'])
    _validated_view(result, manifest, segments)
    return result


def export_review_draft(state, manifest, segments):
    """Return validated, JSON-compatible review view and explicit decisions; no IO."""
    view = _validated_view(state, manifest, segments)
    selected = set(state['selected_candidate_ids'])
    return {'schema_version': 1, 'assembly_fingerprint': state['assembly_fingerprint'],
            'selected_candidate_ids': deepcopy(state['selected_candidate_ids']),
            'observations': deepcopy(view['observations']),
            'decisions': deepcopy(state['decisions']),
            'records': [deepcopy(r) for r in view['records'] if r['candidate_id'] in selected],
            'limitations': 'Reviewer judgments only; not acoustic proof, duplicate verdicts, or publication.'}
