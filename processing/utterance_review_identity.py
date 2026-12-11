"""Canonical, source-bound identity for finalized human utterance reviews."""
from __future__ import annotations
import uuid
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes, validate_sha

FIELDS = frozenset({'identity_version', 'session_id', 'assembly_fingerprint',
                    'transcript_sha256', 'candidate_manifest_sha256', 'review_sha256'})

def utterance_review_identity(session_id, assembly_fingerprint, transcript_sha256,
                              candidate_manifest_sha256, review_sha256):
    try:
        if str(uuid.UUID(session_id)) != session_id:
            raise ValueError('Noncanonical session ID')
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError('Invalid session ID') from exc
    for label, value in [('assembly fingerprint', assembly_fingerprint),
                         ('transcript SHA', transcript_sha256),
                         ('candidate manifest SHA', candidate_manifest_sha256),
                         ('review SHA', review_sha256)]:
        validate_sha(value, label)
    result = {'identity_version': 1, 'session_id': session_id,
              'assembly_fingerprint': assembly_fingerprint,
              'transcript_sha256': transcript_sha256,
              'candidate_manifest_sha256': candidate_manifest_sha256,
              'review_sha256': review_sha256}
    canonical_bytes(result)
    return result

def utterance_review_fingerprint(identity):
    if not isinstance(identity, dict) or set(identity) != FIELDS or type(identity.get('identity_version')) is not int or identity['identity_version'] != 1:
        raise ValueError('Invalid review identity')
    expected = utterance_review_identity(identity['session_id'], identity['assembly_fingerprint'],
                                          identity['transcript_sha256'], identity['candidate_manifest_sha256'],
                                          identity['review_sha256'])
    if identity != expected:
        raise ValueError('Noncanonical review identity')
    return digest_bytes(canonical_bytes(identity))
