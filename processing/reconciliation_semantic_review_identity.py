"""Canonical identity for immutable semantic-review publications (10F.4)."""
from __future__ import annotations

import uuid
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes, validate_sha

IDENTITY_VERSION = 1
ALGORITHM_VERSION = 1
POLICY = 'lexical_review_priority_v1'
FIELDS = {'identity_version', 'algorithm_version', 'priority_policy', 'session_id',
          'assembly_fingerprint', 'transcript_sha256', 'candidate_manifest_sha256',
          'semantic_review_sha256'}


def semantic_review_identity(session_id, assembly_fingerprint, transcript_sha256,
                             candidate_manifest_sha256, semantic_review_sha256,
                             *, algorithm_version=ALGORITHM_VERSION, priority_policy=POLICY):
    try:
        if str(uuid.UUID(session_id)) != session_id:
            raise ValueError('Noncanonical session ID')
    except (TypeError, AttributeError, ValueError) as exc:
        raise ValueError('Invalid session ID') from exc
    for label, value in (('assembly fingerprint', assembly_fingerprint),
                         ('transcript SHA', transcript_sha256),
                         ('candidate manifest SHA', candidate_manifest_sha256),
                         ('semantic review SHA', semantic_review_sha256)):
        validate_sha(value, label)
    if type(algorithm_version) is not int or algorithm_version != ALGORITHM_VERSION or priority_policy != POLICY:
        raise ValueError('Unsupported algorithm or priority policy')
    identity = dict(identity_version=IDENTITY_VERSION, algorithm_version=algorithm_version,
                    priority_policy=priority_policy, session_id=session_id,
                    assembly_fingerprint=assembly_fingerprint, transcript_sha256=transcript_sha256,
                    candidate_manifest_sha256=candidate_manifest_sha256,
                    semantic_review_sha256=semantic_review_sha256)
    canonical_bytes(identity)
    return identity


def semantic_review_fingerprint(identity):
    if not isinstance(identity, dict) or set(identity) != FIELDS or identity.get('identity_version') != IDENTITY_VERSION:
        raise ValueError('Invalid semantic review identity')
    expected = semantic_review_identity(identity['session_id'], identity['assembly_fingerprint'],
                                        identity['transcript_sha256'], identity['candidate_manifest_sha256'],
                                        identity['semantic_review_sha256'],
                                        algorithm_version=identity['algorithm_version'],
                                        priority_policy=identity['priority_policy'])
    if identity != expected:
        raise ValueError('Noncanonical identity')
    return digest_bytes(canonical_bytes(identity))
