"""Verify and discover immutable human-review publications."""
from __future__ import annotations
import json
from pathlib import Path
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.speaker_attribution_discovery import _read_regular_json
from processing.utterance_review_identity import utterance_review_fingerprint
from processing.utterance_review_publisher import _parent, _payload, STAGING
from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_review_service import prepare_review_session, set_review_decision, export_review_draft


def verify_utterance_review(directory, fingerprint, *, expected_identity=None,
                            transcript_path=None):
    folder = Path(directory)
    if folder.is_symlink() or not folder.is_dir() or folder.name != fingerprint:
        raise ValueError('Invalid publication directory')
    if {p.name for p in folder.iterdir()} != {'review.json', 'provenance.json'}:
        raise ValueError('Unexpected publication files')
    review, review_raw = _read_regular_json(folder / 'review.json')
    provenance, prov_raw = _read_regular_json(folder / 'provenance.json')
    if not isinstance(provenance, dict) or set(provenance) != {'schema_version', 'fingerprint', 'identity', 'review_sha256'} or type(provenance['schema_version']) is not int or provenance['schema_version'] != 1:
        raise ValueError('Invalid provenance')
    identity = provenance['identity']
    if utterance_review_fingerprint(identity) != fingerprint or provenance['fingerprint'] != fingerprint:
        raise ValueError('Publication fingerprint mismatch')
    if expected_identity is not None and identity != expected_identity:
        raise ValueError('Unexpected publication identity')
    if review_raw != _payload(identity, review) or prov_raw != canonical_bytes(provenance) + b'\n' or digest_bytes(review_raw) != provenance['review_sha256']:
        raise ValueError('Invalid publication bytes')
    level = 'publication_verified'
    if transcript_path is not None:
        path = Path(transcript_path)
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unsafe transcript source')
        transcript, raw = _read_regular_json(path)
        if digest_bytes(raw) != identity['transcript_sha256']:
            raise ValueError('Transcript source hash mismatch')
        if not isinstance(transcript, dict) or not isinstance(transcript.get('segments'), list):
            raise ValueError('Invalid source transcript')
        segments = transcript['segments']
        manifest = build_review_manifest(identity['assembly_fingerprint'], segments)
        if digest_bytes(canonical_bytes(manifest) + b'\n') != identity['candidate_manifest_sha256']:
            raise ValueError('Candidate manifest source mismatch')
        state = prepare_review_session(manifest, segments, observations=review['observations'],
                                       candidate_ids=review['selected_candidate_ids'])
        for decision in review['decisions']:
            state = set_review_decision(state, manifest, segments,
                                        decision['candidate_id'], decision['decision'])
        if export_review_draft(state, manifest, segments) != review:
            raise ValueError('Review does not match verified source')
        level = 'source_verified'
    return {'classification': 'verified_complete', 'verification_level': level,
            'fingerprint': fingerprint, 'candidate_count': len(review['records']),
            'decision_count': len(review['decisions'])}


def discover_utterance_reviews(session_dir):
    parent = _parent(session_dir, create=False)
    if not parent.exists():
        return []
    rows = []
    for entry in sorted(parent.iterdir(), key=lambda p: p.name):
        row = {'name': entry.name}
        if entry.is_symlink():
            row.update(classification='unknown_entry', action='manual_investigation')
        elif entry.name.startswith(STAGING):
            row.update(classification='incomplete_staging', action='preserve_for_inspection')
        else:
            try:
                row.update(verify_utterance_review(entry, entry.name))
                row['action'] = 'available'
            except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError):
                row.update(classification='corrupt_publication', action='manual_investigation')
        rows.append(row)
    return rows
