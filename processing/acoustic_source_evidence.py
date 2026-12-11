"""Read-only, conservative two-track acoustic evidence diagnostic.

Not diarization, source separation, calibrated speech detection, or echo cancellation.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import wave

import numpy as np
from scipy.signal import correlate, correlation_lags, resample_poly

VERSION = 1
RATE = 8000


def _wav_info(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError('Unsafe WAV input')
    with wave.open(str(p), 'rb') as w:
        if (w.getnchannels(), w.getsampwidth(), w.getcomptype()) != (1, 2, 'NONE'):
            raise ValueError('Expected mono PCM16 WAV')
        rate, frames = w.getframerate(), w.getnframes()
        if not 1 <= rate <= 192000:
            raise ValueError('Invalid sample rate')
    return rate, frames


def _read(path, start, end, rate):
    with wave.open(str(path), 'rb') as w:
        lo, hi = round(start * rate), round(end * rate)
        if hi <= lo or hi > w.getnframes():
            raise ValueError('Invalid window')
        w.setpos(lo)
        raw = w.readframes(hi-lo)
        if len(raw) != (hi-lo)*2:
            raise ValueError('Truncated PCM')
    return np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768


def _sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _rms(x):
    return float(np.sqrt(np.mean(x*x)))


def _speech_proxy(x, rate):
    """Weak speech-likeness indicator, NOT voice activity detection."""
    if len(x) < rate // 4 or _rms(x) < .0015:
        return False
    x = x - np.mean(x)
    spec = np.abs(np.fft.rfft(x))**2
    freq = np.fft.rfftfreq(len(x), 1/rate)
    total = float(np.sum(spec)) + 1e-20
    band = float(np.sum(spec[(freq >= 150) & (freq <= 3500)])) / total
    return band >= .55


def estimate_window(app, mic, *, rate=RATE, max_lag_ms=80):
    """Return bounded NCC lag and diagnostics. Positive lag = mic delayed."""
    a, m = np.asarray(app, dtype=float), np.asarray(mic, dtype=float)
    if a.ndim != 1 or m.ndim != 1 or len(a) != len(m) or len(a) < 100:
        raise ValueError('Invalid window arrays')
    if not np.isfinite(a).all() or not np.isfinite(m).all():
        raise ValueError('Nonfinite samples')
    a, m = a-a.mean(), m-m.mean()
    ra, rm = _rms(a), _rms(m)
    result = {'app_rms': round(ra, 6), 'mic_rms': round(rm, 6),
              'lag_ms': None, 'correlation': None, 'peak_margin': None,
              'mic_speech_proxy': _speech_proxy(m, rate)}
    if ra < .0015 and rm < .0015:
        return {**result, 'classification': 'uncertain', 'reason': 'silence_or_low_signal'}
    if ra < .0015:
        return {**result, 'classification': 'uncertain', 'reason': 'mic_activity_without_application_reference'}
    if rm < .0015:
        return {**result, 'classification': 'uncertain', 'reason': 'microphone_low_signal'}
    max_lag = min(round(max_lag_ms * rate / 1000), len(a)//4)
    if max_lag < 1:
        raise ValueError('Invalid lag bound')
    c = correlate(m, a, mode='full', method='fft')
    lags = correlation_lags(len(m), len(a), mode='full')
    sel = np.abs(lags) <= max_lag
    lag_arr, c = lags[sel], c[sel]
    # Normalize for actual overlap to avoid bias near lag limits.
    sa, sm = np.r_[0., np.cumsum(a*a)], np.r_[0., np.cumsum(m*m)]
    norm = np.empty(len(lag_arr))
    n = len(a)
    for i, lag in enumerate(lag_arr):
        if lag >= 0:
            ea, em = sa[n-lag], sm[n]-sm[lag]
        else:
            k = -lag
            ea, em = sa[n]-sa[k], sm[n-k]
        norm[i] = math.sqrt(max(ea, 0)*max(em, 0))
    corr = np.divide(c, norm, out=np.zeros_like(c), where=norm>1e-12)
    i = int(np.argmax(np.abs(corr)))
    lag = int(lag_arr[i])
    peak = float(abs(corr[i]))
    runner = np.abs(corr[np.abs(lag_arr-lag) > round(.010*rate)])
    margin = peak - (float(np.max(runner)) if len(runner) else 0)
    result.update(lag_ms=round(lag*1000/rate, 3), correlation=round(peak, 5),
                  peak_margin=round(margin, 5))
    # Strong positive matching evidence supports leakage, not absence of local speech.
    # Mixed cannot be asserted from simple residuals: reverberation and AEC distortions confound it.
    if peak >= .75 and margin >= .08:
        return {**result, 'classification': 'likely_remote_leakage',
                'reason': 'strong_cross_track_similarity_local_speech_not_excluded'}
    return {**result, 'classification': 'uncertain', 'reason': 'insufficient_source_discrimination'}


def analyze(app_path, mic_path, *, start=0., end=None, window=2., rate=RATE):
    ar, af = _wav_info(app_path)
    mr, mf = _wav_info(mic_path)
    if ar != mr:
        raise ValueError('Sample rates differ; synchronization unknown')
    duration = min(af, mf)/ar
    if end is None:
        end = min(duration, 20.)
    if not all(math.isfinite(v) for v in (start, end, window)) or not (0 <= start < end <= duration) or window <= 0:
        raise ValueError('Invalid interval')
    count = round((end-start)/window)
    if count < 1 or count > 40 or abs(count*window-(end-start)) > 1e-6:
        raise ValueError('Require 1-40 complete windows')
    records = []
    for i in range(count):
        left, right = start+i*window, start+(i+1)*window
        a, m = _read(app_path, left, right, ar), _read(mic_path, left, right, mr)
        if ar != rate:
            g = math.gcd(ar, rate)
            a, m = resample_poly(a, rate//g, ar//g), resample_poly(m, rate//g, ar//g)
        records.append({'start_seconds': round(left, 6), 'end_seconds': round(right, 6),
                        **estimate_window(a, m, rate=rate)})
    from collections import Counter
    return {'schema_version': VERSION, 'analysis_rate': rate,
            'source_sha256': {'application': _sha(app_path), 'microphone': _sha(mic_path)},
            'source_sample_rate': ar, 'interval_seconds': [start, end],
            'window_seconds': window, 'windows': records,
            'counts': dict(sorted(Counter(r['classification'] for r in records).items())),
            'limitations': 'Window-level exploratory evidence only. Tracks are not sample-clock synchronized. Lag is relative to file starts and may vary. Strong correlation suggests leakage but does not rule out simultaneous local speech. No calibrated VAD, local speech verification, mixed classification, speaker identity, AEC, or source separation.'}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('session_dir', type=Path)
    p.add_argument('--start', type=float, default=0.)
    p.add_argument('--end', type=float)
    p.add_argument('--window', type=float, default=2.)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args(argv)
    root = args.session_dir.expanduser().resolve(strict=True)
    if not root.is_dir() or (root/'audio').is_symlink():
        p.error('Unsafe session directory')
    dest = args.output.expanduser().absolute()
    if dest == root or root in dest.parents or dest.is_symlink():
        p.error('Output must be outside session')
    report = analyze(root/'audio/application.wav', root/'audio/microphone.wav',
                     start=args.start, end=args.end, window=args.window)
    report['session_id'] = root.name
    try:
        with dest.open('x', encoding='utf-8') as f:
            json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
            f.write('\n')
    except FileExistsError:
        p.error('Refusing to overwrite existing output')
    print(json.dumps({'output': str(dest), 'counts': report['counts']}, sort_keys=True))


if __name__ == '__main__':
    main()
