"""Atomic macOS no-replace publication for named speaker views."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.speaker_attribution_publisher import _exclusive_rename, _sync_dir, _write
from processing.speaker_resolution_identity import resolution_fingerprint


def _safe_parent(session_dir):
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid session directory')
    processing = root / 'processing'
    parent = processing / 'speaker_resolution'
    for path in (processing, parent):
        if path.is_symlink() or (path.exists() and not path.is_dir()):
            raise ValueError('Unsafe publication ancestor')
        path.mkdir(exist_ok=True)
    return parent


def publish_resolution(session_dir, identity, resolution):
    fingerprint = resolution_fingerprint(identity)
    if not isinstance(resolution, dict) or resolution.get('session_id') != identity['session_id'] or not isinstance(resolution.get('resolved_segments'), list):
        raise ValueError('Invalid resolution payload')
    if resolution.get('identity_source') != identity['identity_map']['source'] or resolution.get('review_method') != 'human_listening':
        raise ValueError('Resolution identity mismatch')
    rows = resolution['resolved_segments']
    if any(not isinstance(r, dict) or not isinstance(r.get('segment_id'), str) for r in rows) or len({r['segment_id'] for r in rows}) != len(rows):
        raise ValueError('Invalid resolution rows')
    content = canonical_bytes(resolution) + b'\n'
    provenance = {
        'schema_version': 1, 'session_id': identity['session_id'],
        'resolution_fingerprint': fingerprint, 'identity': identity,
        'resolution_sha256': digest_bytes(content),
    }
    provenance_bytes = canonical_bytes(provenance) + b'\n'
    parent = _safe_parent(session_dir)
    destination = parent / fingerprint
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    staging = Path(tempfile.mkdtemp(prefix='.resolution-staging-', dir=parent))
    published = False
    try:
        _write(staging / 'resolved_transcript.json', content)
        _write(staging / 'provenance.json', provenance_bytes)
        _sync_dir(staging)
        _exclusive_rename(staging, destination)
        published = True
        _sync_dir(parent)
        return {'fingerprint': fingerprint, 'path': str(destination), 'checksums': {
            'resolved_transcript.json': digest_bytes(content),
            'provenance.json': digest_bytes(provenance_bytes)}}
    finally:
        if not published and staging.exists():
            shutil.rmtree(staging)
