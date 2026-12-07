"""Read-only discovery and verification of semantic review publications."""
from __future__ import annotations

import json
import re
from pathlib import Path

from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.speaker_attribution_discovery import _read_regular_json
from processing.reconciliation_semantic_review_identity import semantic_review_fingerprint
from processing.reconciliation_semantic_review_publisher import _parent, _validate_review, STAGING

SHA = re.compile(r'^[0-9a-f]{64}$')


def verify_semantic_review(directory, fingerprint, *, expected_identity=None, source_paths=None):
    if not isinstance(fingerprint, str) or not SHA.fullmatch(fingerprint):
        raise ValueError('Invalid fingerprint')
    directory = Path(directory)
    if directory.is_symlink() or not directory.is_dir() or directory.name != fingerprint:
        raise ValueError('Invalid publication directory')
    if {p.name for p in directory.iterdir()} != {'review.json', 'provenance.json'}:
        raise ValueError('Unexpected publication entries')
    review, review_raw = _read_regular_json(directory / 'review.json')
    provenance, provenance_raw = _read_regular_json(directory / 'provenance.json')
    if not isinstance(provenance, dict) or set(provenance) != {'schema_version', 'fingerprint', 'identity', 'review_sha256'} or provenance['schema_version'] != 1:
        raise ValueError('Invalid provenance')
    identity = provenance['identity']
    if semantic_review_fingerprint(identity) != fingerprint or provenance['fingerprint'] != fingerprint:
        raise ValueError('Fingerprint mismatch')
    if expected_identity is not None and identity != expected_identity:
        raise ValueError('Unexpected identity')
    if review_raw != canonical_bytes(review) + b'\n' or provenance_raw != canonical_bytes(provenance) + b'\n':
        raise ValueError('Noncanonical publication')
    if digest_bytes(review_raw) != provenance['review_sha256'] or _validate_review(identity, review) != review_raw:
        raise ValueError('Review checksum or payload mismatch')
    level = 'publication_verified'
    if source_paths is not None:
        if not isinstance(source_paths, dict) or set(source_paths) != {'transcript', 'candidate_manifest'}:
            raise ValueError('Expected transcript and candidate_manifest paths')
        sources = {}
        for key, field in (('transcript', 'transcript_sha256'), ('candidate_manifest', 'candidate_manifest_sha256')):
            path = Path(source_paths[key])
            if path.is_symlink() or not path.is_file():
                raise ValueError('Unsafe source file')
            obj, raw = _read_regular_json(path)
            if digest_bytes(raw) != identity[field]:
                raise ValueError('Source hash mismatch')
            sources[key] = obj
        transcript, manifest = sources['transcript'], sources['candidate_manifest']
        if not isinstance(transcript, dict) or not isinstance(manifest, dict) or manifest.get('assembly_fingerprint') != identity['assembly_fingerprint']:
            raise ValueError('Source identity mismatch')
        from processing.reconciliation_review_manifest import build_review_manifest
        from processing.reconciliation_semantic_review import build_semantic_review
        if manifest != build_review_manifest(identity['assembly_fingerprint'], transcript['segments']):
            raise ValueError('Manifest does not match transcript')
        if review != build_semantic_review(manifest, transcript['segments']):
            raise ValueError('Review does not match source evidence')
        level = 'source_verified'
    return {'classification': 'verified_complete', 'verification_level': level,
            'fingerprint': fingerprint, 'candidate_count': review['candidate_count']}


def discover_semantic_reviews(session_dir):
    parent = _parent(session_dir, create=False)
    if not parent.exists():
        return []
    results = []
    for path in sorted(parent.iterdir(), key=lambda p: p.name):
        row = {'name': path.name}
        if path.is_symlink():
            row.update(classification='unknown_entry', action='manual_investigation')
        elif path.name.startswith(STAGING) and path.is_dir():
            row.update(classification='incomplete_staging', action='preserve_for_inspection')
        elif not SHA.fullmatch(path.name) or not path.is_dir():
            row.update(classification='unknown_entry', action='manual_investigation')
        else:
            try:
                row.update(verify_semantic_review(path, path.name))
                row['action'] = 'available'
            except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                row.update(classification='corrupt_publication', action='manual_investigation')
        results.append(row)
    return results
