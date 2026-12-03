"""Read-only attribution publication verification and discovery."""
from __future__ import annotations

import json
import os
import re
import stat
from pathlib import Path
from processing.speaker_attribution_identity import (attribution_fingerprint,
    canonical_bytes, digest_bytes, validate_sha)

DIGEST = re.compile(r'^[0-9a-f]{64}$')


def _read_regular_json(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Not a regular artifact')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read()
        return json.loads(raw), raw
    finally:
        os.close(fd)


def verify_attribution(directory, fingerprint, *, expected_identity=None,
                       expected_source_hashes=None):
    """Verify identity and derived payload; optionally verify source file bytes.

    expected_source_hashes maps identity digest fields to existing Path objects.
    """
    validate_sha(fingerprint, 'attribution fingerprint')
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir() or directory.name != fingerprint:
        raise ValueError('Invalid publication directory')
    if set(p.name for p in directory.iterdir()) != {'attribution.json', 'provenance.json'}:
        raise ValueError('Unexpected publication entries')
    provenance, prov_raw = _read_regular_json(directory / 'provenance.json')
    payload, payload_raw = _read_regular_json(directory / 'attribution.json')
    if not isinstance(provenance, dict) or set(provenance) != {
        'schema_version', 'session_id', 'attribution_fingerprint', 'identity', 'attribution_sha256'
    } or provenance['schema_version'] != 1:
        raise ValueError('Invalid provenance')
    identity = provenance['identity']
    if attribution_fingerprint(identity) != fingerprint or provenance['attribution_fingerprint'] != fingerprint or provenance['session_id'] != identity['session_id']:
        raise ValueError('Identity mismatch')
    if expected_identity is not None and identity != expected_identity:
        raise ValueError('Unexpected attribution identity')
    if digest_bytes(payload_raw) != provenance['attribution_sha256']:
        raise ValueError('Attribution checksum mismatch')
    if payload_raw != canonical_bytes(payload) + b'\n' or prov_raw != canonical_bytes(provenance) + b'\n':
        raise ValueError('Noncanonical publication JSON')
    if not isinstance(payload, dict) or set(payload) != {'schema_version', 'thresholds', 'reviewed_clusters', 'mixed_clusters', 'attributions'} or payload['schema_version'] != 1:
        raise ValueError('Invalid attribution structure')
    for key in ('thresholds', 'reviewed_clusters', 'mixed_clusters'):
        if payload[key] != identity[key]:
            raise ValueError('Attribution review mismatch')
    rows = payload['attributions']
    if not isinstance(rows, list) or any(not isinstance(r, dict) or not isinstance(r.get('segment_id'), str) for r in rows):
        raise ValueError('Invalid attribution rows')
    if len({r['segment_id'] for r in rows}) != len(rows):
        raise ValueError('Duplicate attribution rows')
    if expected_source_hashes is not None:
        for field in ('transcript_sha256', 'diarization_sha256', 'audio_sha256'):
            if field not in expected_source_hashes:
                raise ValueError('Missing source path')
            path = Path(expected_source_hashes[field])
            if path.is_symlink() or not path.is_file():
                raise ValueError('Invalid source path')
            _, raw = _read_bytes_regular(path)
            if digest_bytes(raw) != identity[field]:
                raise ValueError('Source checksum mismatch')
    return {'classification': 'verified_complete',
            'verification_level': 'source_verified' if expected_source_hashes is not None else 'publication_verified',
            'fingerprint': fingerprint, 'segment_count': len(rows),
            'evidence_level': identity['evidence_level']}


def _read_bytes_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Not a regular file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            raw = stream.read()
        return None, raw
    finally:
        os.close(fd)


def discover_attributions(session_dir):
    """Classify entries without creating, deleting or modifying files."""
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid session directory')
    processing = root / 'processing'
    base = processing / 'speaker_attribution'
    for directory in (processing, base):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError('Invalid attribution ancestor')
    if not base.exists():
        return []
    entries = []
    for path in sorted(base.iterdir(), key=lambda p: p.name):
        item = {'name': path.name}
        if path.is_symlink():
            item.update(classification='unknown_entry', action='manual_investigation')
        elif path.name.startswith('.attribution-staging-') and path.is_dir():
            item.update(classification='incomplete_staging', action='preserve_for_inspection')
        elif not DIGEST.fullmatch(path.name) or not path.is_dir():
            item.update(classification='unknown_entry', action='manual_investigation')
        else:
            try:
                item.update(verify_attribution(path, path.name))
                item['action'] = 'available'
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                item.update(classification='corrupt_publication', action='manual_investigation')
        entries.append(item)
    return entries
