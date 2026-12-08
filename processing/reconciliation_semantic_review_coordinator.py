"""Verified assembly -> immutable semantic review publication (1.7B.10F.5).

Only the semantic-review publication directory is written. No transcript repair,
reconciliation decision, or implicit assembly selection is performed.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from processing.assembly_discovery import discover_assemblies
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes, validate_sha
from processing.speaker_attribution_discovery import _read_regular_json
from processing.reconciliation_review_manifest import build_review_manifest
from processing.reconciliation_semantic_review import build_semantic_review
from processing.reconciliation_semantic_review_identity import (
    semantic_review_identity, semantic_review_fingerprint,
)
from processing.reconciliation_semantic_review_publisher import publish_semantic_review
from processing.reconciliation_semantic_review_discovery import verify_semantic_review


def process_semantic_review(sessions_root, session_id, assembly_fingerprint):
    """Publish or reuse a source-verified semantic review for one explicit assembly.

    Returns action ('published' or 'reused'), fingerprint, verification_level,
    candidate_count, and path. Refuses corrupt existing destinations. A verified
    assembly may still require human reconciliation; this is diagnostic only.
    """
    validate_sha(assembly_fingerprint, 'assembly fingerprint')
    root = Path(sessions_root).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Unsafe sessions root')
    # Discovery validates the session manifest and contributing checkpoints.
    discovery = discover_assemblies(root, session_id)
    matching = [r for r in discovery['assemblies'] if r['name'] == assembly_fingerprint]
    if len(matching) != 1 or matching[0].get('classification') != 'verified_complete' or matching[0].get('verification_level') != 'source_verified':
        raise ValueError('Requested assembly is not source verified')
    session = root / session_id
    assembly = session / 'processing' / 'assembly' / assembly_fingerprint
    for directory in (session, session / 'processing', session / 'processing' / 'assembly', assembly):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError('Unsafe assembly ancestor')
    transcript_path = assembly / 'transcript.json'
    transcript, transcript_raw = _read_regular_json(transcript_path)
    if not isinstance(transcript, dict) or not isinstance(transcript.get('segments'), list):
        raise ValueError('Invalid verified transcript')
    # Detect changes between discovery and reading, before any publication.
    second = discover_assemblies(root, session_id)
    matches = [r for r in second['assemblies'] if r['name'] == assembly_fingerprint]
    if len(matches) != 1 or matches[0].get('classification') != 'verified_complete' or matches[0].get('verification_level') != 'source_verified':
        raise ValueError('Assembly verification changed during processing')

    manifest = build_review_manifest(assembly_fingerprint, transcript['segments'])
    review = build_semantic_review(manifest, transcript['segments'])
    manifest_raw = canonical_bytes(manifest) + b'\n'
    review_raw = canonical_bytes(review) + b'\n'
    identity = semantic_review_identity(session_id, assembly_fingerprint,
        digest_bytes(transcript_raw), digest_bytes(manifest_raw), digest_bytes(review_raw))
    fingerprint = semantic_review_fingerprint(identity)
    destination = session / 'processing' / 'reconciliation_semantic_review' / fingerprint

    # The manifest is derived, not an upstream published artifact. Store a
    # temporary canonical copy for the verifier; never alter session evidence.
    with tempfile.TemporaryDirectory(prefix='mcu-semantic-coordinator-') as tmp:
        manifest_path = Path(tmp) / 'candidate-manifest.json'
        manifest_path.write_bytes(manifest_raw)
        source_paths = {'transcript': transcript_path, 'candidate_manifest': manifest_path}
        def verify():
            result = verify_semantic_review(destination, fingerprint,
                expected_identity=identity, source_paths=source_paths)
            if result.get('classification') != 'verified_complete' or result.get('verification_level') != 'source_verified' or result.get('candidate_count') != review['candidate_count']:
                raise ValueError('Publication failed source verification')
            return result
        if destination.exists() or destination.is_symlink():
            result = verify()
            action = 'reused'
        else:
            try:
                publish_semantic_review(session, identity, review)
                action = 'published'
            except FileExistsError:
                # A competing publisher won the exclusive no-replace race.
                action = 'reused'
            result = verify()
    return {'action': action, 'fingerprint': fingerprint,
            'verification_level': result['verification_level'],
            'candidate_count': result['candidate_count'], 'path': str(destination)}
