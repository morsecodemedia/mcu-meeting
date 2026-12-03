"""Explicit attribution publication coordinator; no automatic manifest updates."""
from __future__ import annotations

import json
from pathlib import Path
from processing.speaker_attribution import AttributionThresholds, attribute_segments
from processing.speaker_attribution_identity import (attribution_identity,
    attribution_fingerprint, digest_bytes)
from processing.speaker_attribution_publisher import publish_attribution
from processing.speaker_attribution_discovery import verify_attribution, _read_bytes_regular


def _load_json_with_hash(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Invalid source file')
    _, raw = _read_bytes_regular(path)
    return json.loads(raw), digest_bytes(raw)


def process_speaker_attribution(session_dir, session_id, assembly_fingerprint,
                                transcript_path, diarization_path, audio_path,
                                reviewed_clusters, mixed_clusters, thresholds=None,
                                *, evidence_level='legacy_experimental',
                                model_provenance=None):
    """Reuse verified result or publish new result; never overwrite existing.

    Caller must supply explicit source paths. Legacy experimental results stay
    labeled as such, even when source bytes are matched by caller-provided hash.
    """
    transcript, transcript_sha = _load_json_with_hash(transcript_path)
    diarization, diar_sha = _load_json_with_hash(diarization_path)
    _, audio_raw = _read_bytes_regular(Path(audio_path))
    audio_sha = digest_bytes(audio_raw)
    if diarization.get('session_id') != session_id:
        raise ValueError('Diarization session mismatch')
    if diarization.get('source') != 'application_audio':
        raise ValueError('Unexpected diarization source')
    if not isinstance(transcript, dict) or not isinstance(transcript.get('segments'), list):
        raise ValueError('Invalid transcript')
    if thresholds is None:
        thresholds = AttributionThresholds()
    identity = attribution_identity(session_id, assembly_fingerprint,
        transcript_sha, diar_sha, audio_sha, reviewed_clusters, mixed_clusters,
        thresholds, evidence_level=evidence_level, model_provenance=model_provenance)
    fingerprint = attribution_fingerprint(identity)
    destination = Path(session_dir) / 'processing' / 'speaker_attribution' / fingerprint
    source_paths = {'transcript_sha256': transcript_path,
                    'diarization_sha256': diarization_path, 'audio_sha256': audio_path}
    if destination.exists() or destination.is_symlink():
        report = verify_attribution(destination, fingerprint,
                                    expected_identity=identity,
                                    expected_source_hashes=source_paths)
        return {'action': 'reused', **report}
    # pyannote experimental JSON stores source on the parent object; normalize
    # in-memory only. Do not alter the original file or claim verified provenance.
    diar_for_engine = dict(diarization)
    diar_for_engine['speaker_turns'] = [
        {**turn, 'source': turn.get('source', diarization['source'])}
        for turn in diarization['speaker_turns']
    ]
    attribution = attribute_segments(transcript, diar_for_engine,
                                     reviewed_clusters, mixed_clusters, thresholds)
    published = publish_attribution(session_dir, identity, attribution)
    report = verify_attribution(destination, fingerprint,
                                expected_identity=identity,
                                expected_source_hashes=source_paths)
    return {'action': 'published', **published, **report}
