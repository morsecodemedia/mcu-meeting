"""Verified upstream attribution -> immutable provisional named resolution."""
from __future__ import annotations

import json
from pathlib import Path

from processing.speaker_attribution_identity import digest_bytes, validate_sha
from processing.speaker_attribution_discovery import verify_attribution, _read_bytes_regular
from processing.speaker_resolution import resolve_speakers
from processing.speaker_resolution_identity import resolution_identity, resolution_fingerprint
from processing.speaker_resolution_discovery import verify_resolution
from processing.speaker_resolution_publisher import publish_resolution


def _load(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Unsafe input file')
    _, raw = _read_bytes_regular(path)
    return json.loads(raw), digest_bytes(raw)


def process_speaker_resolution(session_dir, session_id, assembly_fingerprint,
                               attribution_fingerprint, identity_map):
    """Verify immutable upstream inputs; publish or reuse, never overwrite.

    Does not update session state, repair reconciliation, or name microphone audio.
    """
    validate_sha(assembly_fingerprint, 'assembly fingerprint')
    validate_sha(attribution_fingerprint, 'attribution fingerprint')
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir() or root.name != session_id:
        raise ValueError('Invalid session directory')
    assembly_dir = root / 'processing' / 'assembly' / assembly_fingerprint
    upstream_dir = root / 'processing' / 'speaker_attribution' / attribution_fingerprint
    for directory in (assembly_dir, upstream_dir):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError('Unsafe upstream directory')
    transcript_path = assembly_dir / 'transcript.json'
    attribution_path = upstream_dir / 'attribution.json'
    transcript, transcript_sha = _load(transcript_path)
    attribution, attribution_sha = _load(attribution_path)
    # Source-hash verification requires the original experimental diarization
    # path, which may no longer exist. Here we verify the immutable upstream
    # publication, its identity, and the current transcript bytes.
    upstream = verify_attribution(upstream_dir, attribution_fingerprint)
    provenance, _ = _load(upstream_dir / 'provenance.json')
    upstream_identity = provenance['identity']
    if upstream_identity['session_id'] != session_id or upstream_identity['assembly_fingerprint'] != assembly_fingerprint or upstream_identity['transcript_sha256'] != transcript_sha:
        raise ValueError('Upstream source binding mismatch')
    if not isinstance(transcript, dict) or not isinstance(transcript.get('segments'), list):
        raise ValueError('Invalid transcript')
    # Reconciliation findings are part of the transcript bytes and fingerprint.
    identity = resolution_identity(session_id, assembly_fingerprint, transcript_sha,
        attribution_fingerprint, attribution_sha, identity_map,
        evidence_level=upstream['evidence_level'])
    fingerprint = resolution_fingerprint(identity)
    destination = root / 'processing' / 'speaker_resolution' / fingerprint
    source_paths = {'transcript_sha256': transcript_path,
                    'attribution_sha256': attribution_path}
    if destination.exists() or destination.is_symlink():
        report = verify_resolution(destination, fingerprint,
            expected_identity=identity, expected_source_hashes=source_paths)
        return {'action': 'reused', **report}
    resolved = resolve_speakers(transcript, attribution, identity_map,
                                session_id=session_id)
    published = publish_resolution(root, identity, resolved)
    report = verify_resolution(destination, fingerprint,
        expected_identity=identity, expected_source_hashes=source_paths)
    return {'action': 'published', **published, **report}
