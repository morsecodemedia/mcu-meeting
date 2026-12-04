"""Read-only bounded PCM16 session-wide microphone evidence (1.7B.10E.2).

Window timestamps are common nominal capture-time coordinates, NOT proof of
sample-accurate device synchronization. No speaker or speech inference.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import stat
import wave
from collections import Counter

import numpy as np
from processing.microphone_measurements import measure_microphone_window

SCHEMA_VERSION = 1
MAX_WINDOWS = 10000
MAX_WINDOW_SECONDS = 12.0
MAX_SAMPLE_RATE = 192000


def _regular(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Invalid input path: {path}')
    return path


def _hash_file(path):
    digest = hashlib.sha256()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('Input is not regular')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
    finally:
        os.close(fd)
    return digest.hexdigest()


def _audio_info(wav):
    if (wav.getnchannels() != 1 or wav.getsampwidth() != 2 or
            wav.getcomptype() != 'NONE' or not 0 < wav.getframerate() <= MAX_SAMPLE_RATE):
        raise ValueError('Requires mono PCM16 WAV at <=192 kHz')
    return {'sample_rate': wav.getframerate(), 'frames': wav.getnframes()}


def _positive_seconds(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
        raise ValueError(f'Invalid {label}')
    return float(value)


def _read_frames(wav, first, count):
    wav.setpos(first)
    raw = wav.readframes(count)
    if len(raw) != count * 2:
        raise ValueError('Truncated PCM data')
    return np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768.0


def analyze_session(application_path, microphone_path, *, window_seconds=8.0,
                    stride_seconds=None, max_windows=MAX_WINDOWS,
                    expected_hashes=None, session_id=None):
    """Process matched nominal-time windows, streaming one window per track.

    No output file writes. Caller chooses a destination outside capture artifacts.
    The tail shorter than a complete window is excluded and reported.
    """
    app = _regular(application_path)
    mic = _regular(microphone_path)
    if app.resolve() == mic.resolve():
        raise ValueError('Tracks must be distinct')
    window_seconds = _positive_seconds(window_seconds, 'window_seconds')
    if window_seconds > MAX_WINDOW_SECONDS:
        raise ValueError('Window exceeds 12-second adapter limit')
    stride_seconds = window_seconds if stride_seconds is None else _positive_seconds(stride_seconds, 'stride_seconds')
    if stride_seconds < window_seconds:
        raise ValueError('Overlapping analysis windows not supported')
    if isinstance(max_windows, bool) or not isinstance(max_windows, int) or not 1 <= max_windows <= MAX_WINDOWS:
        raise ValueError('Invalid max_windows')
    if session_id is not None and (not isinstance(session_id, str) or not session_id.strip()):
        raise ValueError('Invalid session_id')
    if expected_hashes is not None and (not isinstance(expected_hashes, dict) or
            set(expected_hashes) != {'application', 'microphone'} or
            any(not isinstance(v, str) or len(v) != 64 or any(c not in '0123456789abcdef' for c in v) for v in expected_hashes.values())):
        raise ValueError('Invalid expected_hashes')

    before = {'application': _hash_file(app), 'microphone': _hash_file(mic)}
    if expected_hashes is not None and before != expected_hashes:
        raise ValueError('Audio source hash mismatch')
    with wave.open(str(app), 'rb') as aw, wave.open(str(mic), 'rb') as mw:
        ai, mi = _audio_info(aw), _audio_info(mw)
        if ai['sample_rate'] != mi['sample_rate']:
            raise ValueError('Sample rates differ; resampling not implemented')
        rate = ai['sample_rate']
        window_frames = round(window_seconds * rate)
        stride_frames = round(stride_seconds * rate)
        if window_frames < 2 or stride_frames < window_frames:
            raise ValueError('Window or stride too short at sample rate')
        common = min(ai['frames'], mi['frames'])
        total = 0 if common < window_frames else 1 + (common - window_frames) // stride_frames
        if total > max_windows:
            raise ValueError('Window count exceeds bound; choose larger stride')
        records = []
        for index in range(total):
            first = index * stride_frames
            a = _read_frames(aw, first, window_frames)
            m = _read_frames(mw, first, window_frames)
            result = measure_microphone_window(a, m, rate, source_ref=f'window-{index:06d}')
            records.append({'id': f'window-{index:06d}',
                            'start_frame': first, 'end_frame': first + window_frames,
                            'start_seconds': first / rate,
                            'end_seconds': (first + window_frames) / rate,
                            'result': result})
    after = {'application': _hash_file(app), 'microphone': _hash_file(mic)}
    if before != after:
        raise ValueError('Source changed during analysis')
    counts = dict(sorted(Counter(x['result']['evaluation']['classification'] for x in records).items()))
    return {'schema_version': SCHEMA_VERSION, 'session_id': session_id,
            'policy': 'conservative_option_a', 'source_sha256': before,
            'audio': {'sample_rate': rate, 'application_frames': ai['frames'],
                      'microphone_frames': mi['frames'], 'common_frames': common,
                      'trailing_common_frames_excluded': common - (records[-1]['end_frame'] if records else 0)},
            'window_frames': window_frames, 'stride_frames': stride_frames,
            'counts': counts, 'windows': records}


def review_manifest(report, *, count=20):
    """Deterministic classification-stratified UNLABELED review suggestions.

    Not a balanced ground-truth set: local-only/mixed/silence require human labels.
    """
    if not isinstance(report, dict) or not isinstance(report.get('windows'), list):
        raise ValueError('Invalid report')
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError('Invalid review count')
    groups = {}
    for row in report['windows']:
        classification = row['result']['evaluation']['classification']
        groups.setdefault(classification, []).append(row)
    selected = []
    keys = sorted(groups)
    while len(selected) < min(count, len(report['windows'])):
        advanced = False
        for key in keys:
            if groups[key]:
                selected.append(groups[key].pop(0))
                advanced = True
                if len(selected) == count:
                    break
        if not advanced:
            break
    return {'schema_version': 1, 'session_id': report.get('session_id'),
            'source_sha256': report['source_sha256'],
            'selection_method': 'classification_round_robin_chronological',
            'limitations': 'Unlabeled candidates, not balanced ground truth',
            'windows': [{'id': r['id'], 'start_seconds': r['start_seconds'],
                         'end_seconds': r['end_seconds'],
                         'acoustic_classification': r['result']['evaluation']['classification'],
                         'human_review': None} for r in selected]}


def _write_new(path, data):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Unsafe output path')
    with path.open('xb') as stream:
        stream.write((json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + '\n').encode())
        stream.flush()
        os.fsync(stream.fileno())


def main(argv=None):
    parser = argparse.ArgumentParser(description='Read-only dual-track acoustic evidence; output files are new-only')
    parser.add_argument('application_wav', type=Path)
    parser.add_argument('microphone_wav', type=Path)
    parser.add_argument('--session-id')
    parser.add_argument('--window-seconds', type=float, default=8.0)
    parser.add_argument('--stride-seconds', type=float)
    parser.add_argument('--expected-hashes', type=Path, help='JSON mapping application/microphone to SHA-256')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--review-output', type=Path)
    parser.add_argument('--review-count', type=int, default=20)
    args = parser.parse_args(argv)
    expected = json.loads(_regular(args.expected_hashes).read_text()) if args.expected_hashes else None
    # Never write alongside capture files: output is explicitly external to both WAV parents.
    for output in (args.output, args.review_output):
        if output is not None and (output.resolve() == args.application_wav.resolve() or
                                   output.resolve() == args.microphone_wav.resolve() or
                                   output.parent.resolve() in (args.application_wav.parent.resolve(), args.microphone_wav.parent.resolve())):
            parser.error('Refusing output in capture audio directory')
    report = analyze_session(args.application_wav, args.microphone_wav,
                             window_seconds=args.window_seconds, stride_seconds=args.stride_seconds,
                             expected_hashes=expected, session_id=args.session_id)
    if args.review_output is not None:
        if args.review_output.resolve() == args.output.resolve():
            parser.error('Output paths must differ')
        if args.review_output.exists() or args.review_output.is_symlink():
            parser.error('Review output already exists')
    _write_new(args.output, report)
    if args.review_output is not None:
        _write_new(args.review_output, review_manifest(report, count=args.review_count))
    print(json.dumps({'windows': len(report['windows']), 'counts': report['counts'],
                      'output': str(args.output)}, sort_keys=True))


if __name__ == '__main__':
    main()
