"""Bounded, optional, non-authoritative capture timing inspection."""
import json
import math
import wave
from pathlib import Path

MAX_BYTES = 65536


def inspect_sidecar(path, expected_source, *, wav_path=None):
    """Return unavailable, invalid, inconsistent, or observed_not_aligned.

    A missing sidecar never invalidates a WAV. A present but mismatched sidecar
    is not accepted as timing evidence. No files are written.
    """
    path = Path(path)
    if path.is_symlink():
        return {'status': 'invalid'}
    if not path.exists():
        return {'status': 'unavailable'}
    try:
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise ValueError('invalid sidecar file')
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or type(data.get('schema_version')) is not int or data['schema_version'] != 1 or data.get('source') != expected_source:
            raise ValueError('identity')
        if data.get('timing_quality') != 'observed_not_aligned':
            raise ValueError('quality')
        domains = {'application_audio': 'coremedia_pts', 'microphone_audio': 'av_audio_sample_time'}
        if data.get('clock_domain') != domains.get(expected_source):
            raise ValueError('domain')
        for key in ('callback_count', 'frame_count', 'invalid_timestamp_count', 'discontinuity_count'):
            if type(data.get(key)) is not int or data[key] < 0:
                raise ValueError(key)
        if not isinstance(data.get('events'), list) or len(data['events']) > 16:
            raise ValueError('events')
        for key in ('first_timestamp_seconds', 'last_timestamp_seconds'):
            value = data.get(key)
            if value is not None and (type(value) not in (float, int) or not math.isfinite(value) or value < 0):
                raise ValueError(key)
        if (data['first_timestamp_seconds'] is None) != (data['last_timestamp_seconds'] is None):
            raise ValueError('partial timestamp')
        if data['first_timestamp_seconds'] is not None and data['last_timestamp_seconds'] < data['first_timestamp_seconds']:
            raise ValueError('reversed timestamp')
        if wav_path is not None:
            wav_path = Path(wav_path)
            if wav_path.is_symlink() or not wav_path.is_file():
                raise ValueError('unsafe WAV')
            with wave.open(str(wav_path), 'rb') as wav:
                if (wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (1, 2, 'NONE'):
                    raise ValueError('unsupported WAV')
                if data['frame_count'] != wav.getnframes():
                    return {'status': 'inconsistent', 'reason': 'wav_frame_count_mismatch'}
        return {'status': 'observed_not_aligned', 'path': str(path.relative_to(path.parent.parent))}
    except (OSError, ValueError, UnicodeError, TypeError, KeyError, wave.Error):
        return {'status': 'invalid'}
