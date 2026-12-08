"""10F.7C.2A: verified local review loading and bounded PCM audio access."""
from __future__ import annotations

import json
import math
import os
import stat
import wave
from pathlib import Path

from processing.assembly_discovery import discover_assemblies, _read_json
from processing.reconciliation_review_manifest import build_review_manifest
from processing.utterance_review_service import prepare_review_session
from session import manager

MAX_SECONDS = 30.0
MAX_RATE = 192000
MAX_FRAMES = int(MAX_SECONDS * MAX_RATE)


def _safe_regular(path, root):
    """Reject symlink components and nonregular files; return an absolute path."""
    path = Path(path).absolute()
    root = Path(root).absolute()
    if path != root and root not in path.parents:
        raise ValueError('Path escapes session')
    current = path
    while True:
        if current.is_symlink():
            raise ValueError('Symlinked path component')
        if current == root:
            break
        current = current.parent
    if not stat.S_ISREG(path.stat(follow_symlinks=False).st_mode):
        raise ValueError('Expected regular file')
    return path


def load_verified_review_session(sessions_root, session_id, assembly_fingerprint, *,
                                 observations=None, candidate_ids=None):
    """Verify upstream assembly and prepare a headless draft; never write files."""
    root = Path(sessions_root).expanduser().resolve(strict=True)
    folder = manager._session_dir(root, session_id)
    report = discover_assemblies(root, session_id)
    matching = [a for a in report['assemblies'] if a['name'] == assembly_fingerprint]
    if len(matching) != 1 or matching[0].get('classification') != 'verified_complete' or matching[0].get('verification_level') != 'source_verified':
        raise ValueError('Assembly is not source verified')
    transcript_path = _safe_regular(folder / 'processing' / 'assembly' / assembly_fingerprint / 'transcript.json', folder)
    transcript = _read_json(transcript_path)
    if transcript.get('segment_count') != len(transcript.get('segments', [])):
        raise ValueError('Invalid transcript segment count')
    # Discovery verified the assembly immediately before this read; immutable
    # publication paths must not be modified concurrently by other processes.
    manifest = build_review_manifest(assembly_fingerprint, transcript['segments'])
    state = prepare_review_session(manifest, transcript['segments'], observations=observations,
                                   candidate_ids=candidate_ids)
    return {'schema_version': 1, 'session_id': session_id,
            'assembly_fingerprint': assembly_fingerprint,
            'verification_level': 'source_verified', 'manifest': manifest,
            'segments': transcript['segments'], 'state': state}


def audio_window(session_dir, track, start_seconds, end_seconds):
    """Read bounded mono PCM16 WAV excerpt; return raw PCM bytes and metadata.

    Caller handles playback. No resampling, audio device access or file writes.
    """
    if track not in ('application', 'microphone'):
        raise ValueError('Unsupported audio track')
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in (start_seconds, end_seconds)):
        raise ValueError('Invalid audio interval')
    if start_seconds < 0 or end_seconds <= start_seconds or end_seconds - start_seconds > MAX_SECONDS:
        raise ValueError('Audio window exceeds bound')
    root = Path(session_dir).expanduser().absolute()
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Unsafe session directory')
    path = _safe_regular(root / 'audio' / (track + '.wav'), root)
    # Open without following the final symlink; ancestor checks above prevent
    # ordinary path traversal. File descriptors are never exposed to callers.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Audio source is not regular')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            with wave.open(stream, 'rb') as wav:
                rate = wav.getframerate()
                if wav.getnchannels() != 1 or wav.getsampwidth() != 2 or wav.getcomptype() != 'NONE' or not 1 <= rate <= MAX_RATE:
                    raise ValueError('Expected mono PCM16 WAV')
                first = int(start_seconds * rate)
                last = int(end_seconds * rate)
                if last <= first or last > wav.getnframes() or last - first > MAX_FRAMES:
                    raise ValueError('Audio window outside recording')
                wav.setpos(first)
                pcm = wav.readframes(last - first)
                if len(pcm) != (last - first) * 2:
                    raise ValueError('Truncated PCM data')
                return {'schema_version': 1, 'track': track, 'sample_rate': rate,
                        'channels': 1, 'sample_width_bytes': 2,
                        'start_frame': first, 'end_frame': last, 'pcm_bytes': pcm}
    finally:
        os.close(fd)
