"""Read-only integrity verification of named speaker publications."""
from __future__ import annotations

import json
import re
from pathlib import Path

from processing.speaker_attribution_identity import canonical_bytes, digest_bytes, validate_sha
from processing.speaker_attribution_discovery import _read_regular_json
from processing.speaker_resolution_identity import resolution_fingerprint

DIGEST = re.compile(r'^[0-9a-f]{64}$')


def verify_resolution(directory, fingerprint, *, expected_identity=None,
                      expected_source_hashes=None):
    validate_sha(fingerprint, 'resolution fingerprint')
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir() or directory.name != fingerprint:
        raise ValueError('Invalid resolution directory')
    if {p.name for p in directory.iterdir()} != {'resolved_transcript.json', 'provenance.json'}:
        raise ValueError('Unexpected publication entries')
    provenance, prov_raw = _read_regular_json(directory / 'provenance.json')
    payload, payload_raw = _read_regular_json(directory / 'resolved_transcript.json')
    if not isinstance(provenance, dict) or set(provenance) != {
        'schema_version', 'session_id', 'resolution_fingerprint', 'identity', 'resolution_sha256'
    } or provenance['schema_version'] != 1:
        raise ValueError('Invalid provenance')
    identity = provenance['identity']
    if resolution_fingerprint(identity) != fingerprint or provenance['resolution_fingerprint'] != fingerprint or provenance['session_id'] != identity['session_id']:
        raise ValueError('Resolution identity mismatch')
    if expected_identity is not None and identity != expected_identity:
        raise ValueError('Unexpected resolution identity')
    if digest_bytes(payload_raw) != provenance['resolution_sha256']:
        raise ValueError('Resolution checksum mismatch')
    if payload_raw != canonical_bytes(payload) + b'\n' or prov_raw != canonical_bytes(provenance) + b'\n':
        raise ValueError('Noncanonical publication')
    if not isinstance(payload, dict) or set(payload) != {'schema_version', 'session_id', 'identity_source', 'review_method', 'resolved_segments'} or payload['schema_version'] != 1 or payload['session_id'] != identity['session_id'] or payload['identity_source'] != identity['identity_map']['source'] or payload['review_method'] != 'human_listening':
        raise ValueError('Invalid resolved payload')
    rows = payload['resolved_segments']
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get('segment_id'), str) for r in rows) or len({r['segment_id'] for r in rows}) != len(rows):
        raise ValueError('Invalid resolution rows')
    for row in rows:
        if row.get('status') != 'named_candidate' and (row.get('speaker_name') is not None or row.get('speaker_role') is not None):
            raise ValueError('Name assigned to non-candidate')
    if expected_source_hashes is not None:
        from processing.speaker_attribution_discovery import _read_bytes_regular
        for field in ('transcript_sha256', 'attribution_sha256'):
            path = Path(expected_source_hashes[field])
            if path.is_symlink() or not path.is_file():
                raise ValueError('Unsafe source')
            _, raw = _read_bytes_regular(path)
            if digest_bytes(raw) != identity[field]:
                raise ValueError('Source checksum mismatch')
    return {'classification': 'verified_complete', 'verification_level':
            'source_verified' if expected_source_hashes is not None else 'publication_verified',
            'fingerprint': fingerprint, 'segment_count': len(rows),
            'evidence_level': identity['evidence_level']}


def discover_resolutions(session_dir):
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid session directory')
    processing = root / 'processing'
    base = processing / 'speaker_resolution'
    for path in (processing, base):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError('Unsafe publication ancestor')
    if not base.exists():
        return []
    results = []
    for path in sorted(base.iterdir(), key=lambda p: p.name):
        row = {'name': path.name}
        if path.is_symlink():
            row.update(classification='unknown_entry', action='manual_investigation')
        elif path.name.startswith('.resolution-staging-') and path.is_dir():
            row.update(classification='incomplete_staging', action='preserve_for_inspection')
        elif not DIGEST.fullmatch(path.name) or not path.is_dir():
            row.update(classification='unknown_entry', action='manual_investigation')
        else:
            try:
                row.update(verify_resolution(path, path.name))
                row['action'] = 'available'
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                row.update(classification='corrupt_publication', action='manual_investigation')
        results.append(row)
    return results
