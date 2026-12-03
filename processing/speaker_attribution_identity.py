"""Canonical content identity for derived speaker attribution publications."""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from processing.speaker_attribution import AttributionThresholds

SHA = re.compile(r'^[0-9a-f]{64}$')
ALGORITHM_VERSION = 1
IDENTITY_VERSION = 1


def canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False, allow_nan=False).encode('utf-8')


def digest_bytes(content):
    return hashlib.sha256(content).hexdigest()


def validate_sha(value, label):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError(f'Invalid {label}')
    return value


def attribution_identity(session_id, assembly_fingerprint, transcript_sha256,
                         diarization_sha256, audio_sha256, reviewed_clusters,
                         mixed_clusters, thresholds=None, *, evidence_level='legacy_experimental',
                         model_provenance=None):
    """Bind input bytes, review decisions, thresholds and evidence status.

    Legacy evidence is explicitly *not* verified inference provenance.
    """
    try:
        if str(uuid.UUID(session_id)) != session_id:
            raise ValueError('Noncanonical session UUID')
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError('Invalid session ID') from exc
    for label, value in [('assembly fingerprint', assembly_fingerprint),
                         ('transcript SHA256', transcript_sha256),
                         ('diarization SHA256', diarization_sha256),
                         ('audio SHA256', audio_sha256)]:
        validate_sha(value, label)
    if thresholds is None:
        thresholds = AttributionThresholds()
    if not isinstance(thresholds, AttributionThresholds):
        raise ValueError('Invalid thresholds')
    def speakers(value):
        if not isinstance(value, (set, frozenset, tuple, list)) or any(
            not isinstance(s, str) or not s for s in value
        ) or len(value) != len(set(value)):
            raise ValueError('Invalid speaker review')
        return sorted(value)
    reviewed, mixed = speakers(reviewed_clusters), speakers(mixed_clusters)
    if set(reviewed) & set(mixed):
        raise ValueError('Overlapping review clusters')
    if evidence_level not in ('legacy_experimental', 'verified_inference'):
        raise ValueError('Invalid evidence level')
    if evidence_level == 'verified_inference':
        if not isinstance(model_provenance, dict) or not model_provenance.get('model_id') or not model_provenance.get('model_revision') or not isinstance(model_provenance.get('inference_config'), dict):
            raise ValueError('Verified inference requires model provenance')
    elif model_provenance is not None:
        raise ValueError('Legacy evidence cannot claim model provenance')
    result = {
        'identity_version': IDENTITY_VERSION,
        'algorithm_version': ALGORITHM_VERSION,
        'session_id': session_id,
        'assembly_fingerprint': assembly_fingerprint,
        'transcript_sha256': transcript_sha256,
        'diarization_sha256': diarization_sha256,
        'audio_sha256': audio_sha256,
        'evidence_level': evidence_level,
        'model_provenance': model_provenance,
        'reviewed_clusters': reviewed,
        'mixed_clusters': mixed,
        'thresholds': {
            'min_coverage': thresholds.min_coverage,
            'min_dominance': thresholds.min_dominance,
            'max_mixed_overlap_seconds': thresholds.max_mixed_overlap_seconds,
        },
    }
    canonical_bytes(result)
    return result


def attribution_fingerprint(identity):
    if not isinstance(identity, dict) or set(identity) != {
        'identity_version', 'algorithm_version', 'session_id', 'assembly_fingerprint',
        'transcript_sha256', 'diarization_sha256', 'audio_sha256', 'evidence_level',
        'model_provenance', 'reviewed_clusters', 'mixed_clusters', 'thresholds'
    }:
        raise ValueError('Invalid attribution identity fields')
    reconstructed = attribution_identity(
        identity['session_id'], identity['assembly_fingerprint'],
        identity['transcript_sha256'], identity['diarization_sha256'],
        identity['audio_sha256'], identity['reviewed_clusters'],
        identity['mixed_clusters'], AttributionThresholds(**identity['thresholds']),
        evidence_level=identity['evidence_level'], model_provenance=identity['model_provenance'])
    if identity != reconstructed or identity['identity_version'] != IDENTITY_VERSION or identity['algorithm_version'] != ALGORITHM_VERSION:
        raise ValueError('Noncanonical attribution identity')
    return digest_bytes(canonical_bytes(identity))
