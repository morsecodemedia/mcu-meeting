"""Canonical identity for a published, provisional named speaker view."""
from __future__ import annotations

import uuid
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes, validate_sha

IDENTITY_VERSION = 1
RESOLVER_VERSION = 1


def resolution_identity(session_id, assembly_fingerprint, transcript_sha256,
                        attribution_fingerprint, attribution_sha256,
                        identity_map, *, evidence_level='legacy_experimental'):
    try:
        if str(uuid.UUID(session_id)) != session_id:
            raise ValueError('Noncanonical session ID')
    except (TypeError, AttributeError, ValueError) as exc:
        raise ValueError('Invalid session ID') from exc
    for label, value in (
        ('assembly fingerprint', assembly_fingerprint),
        ('transcript hash', transcript_sha256),
        ('attribution fingerprint', attribution_fingerprint),
        ('attribution hash', attribution_sha256),
    ):
        validate_sha(value, label)
    if evidence_level not in ('legacy_experimental', 'verified_inference'):
        raise ValueError('Invalid evidence level')
    if not isinstance(identity_map, dict) or set(identity_map) != {
        'schema_version', 'session_id', 'source', 'review_method', 'speakers'
    } or identity_map['schema_version'] != 1 or identity_map['session_id'] != session_id or identity_map['review_method'] != 'human_listening' or identity_map['source'] != 'application_audio':
        raise ValueError('Invalid identity map')
    if not isinstance(identity_map['speakers'], dict) or not identity_map['speakers']:
        raise ValueError('Invalid speaker identities')
    seen = set()
    for cluster, person in identity_map['speakers'].items():
        if not isinstance(cluster, str) or not cluster or not isinstance(person, dict) or set(person) != {'name', 'role'}:
            raise ValueError('Invalid speaker entry')
        if any(not isinstance(person[k], str) or not person[k].strip() for k in ('name', 'role')):
            raise ValueError('Invalid speaker metadata')
        name = person['name'].strip().casefold()
        if name in seen:
            raise ValueError('Duplicate speaker identity')
        seen.add(name)
    identity = {
        'identity_version': IDENTITY_VERSION,
        'resolver_version': RESOLVER_VERSION,
        'session_id': session_id,
        'assembly_fingerprint': assembly_fingerprint,
        'transcript_sha256': transcript_sha256,
        'attribution_fingerprint': attribution_fingerprint,
        'attribution_sha256': attribution_sha256,
        'identity_map': identity_map,
        'evidence_level': evidence_level,
    }
    canonical_bytes(identity)
    return identity


def resolution_fingerprint(identity):
    if not isinstance(identity, dict) or set(identity) != {
        'identity_version', 'resolver_version', 'session_id', 'assembly_fingerprint',
        'transcript_sha256', 'attribution_fingerprint', 'attribution_sha256',
        'identity_map', 'evidence_level'
    } or identity['identity_version'] != IDENTITY_VERSION or identity['resolver_version'] != RESOLVER_VERSION:
        raise ValueError('Invalid resolution identity')
    expected = resolution_identity(
        identity['session_id'], identity['assembly_fingerprint'],
        identity['transcript_sha256'], identity['attribution_fingerprint'],
        identity['attribution_sha256'], identity['identity_map'],
        evidence_level=identity['evidence_level'])
    if identity != expected:
        raise ValueError('Noncanonical resolution identity')
    return digest_bytes(canonical_bytes(identity))
