"""Read-only, experimental echo explainability. No speaker or local-speech decisions."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from scipy.linalg import solve
from scipy.signal import correlate, correlation_lags, resample_poly

import wave


def read_pcm16_window(path, start, end):
    with wave.open(str(path), 'rb') as wav:
        rate = wav.getframerate()
        if (wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (1, 2, 'NONE'):
            raise ValueError('Expected mono PCM16 WAV')
        first, last = round(start * rate), round(end * rate)
        if first < 0 or last <= first or last > wav.getnframes():
            raise ValueError('Window exceeds WAV')
        wav.setpos(first)
        raw = wav.readframes(last-first)
        if len(raw) != (last-first)*2:
            raise ValueError('Truncated audio')
        return np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768, rate

RATE = 8000
VERSION = 1


def _sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def _reference_matrix(app, lag, taps):
    """For positive lag, mic[t] is predicted from app[t-lag-k]."""
    indices = np.arange(len(app))[:, None] - lag - np.arange(taps)[None, :]
    return np.where((indices >= 0) & (indices < len(app)), app[np.clip(indices, 0, len(app)-1)], 0.)


def _candidate_lags(a, m, rate, max_lag_ms, top=4):
    # Train-only delay candidates; no assumptions about PHAT confidence.
    c = correlate(m, a, mode='full', method='fft')
    lags = correlation_lags(len(m), len(a), mode='full')
    bound = round(max_lag_ms * rate / 1000)
    mask = np.abs(lags) <= bound
    values, ls = np.abs(c[mask]), lags[mask]
    chosen = []
    for index in np.argsort(values)[::-1]:
        lag = int(ls[index])
        if all(abs(lag - prev) >= max(1, rate // 500) for prev in chosen):
            chosen.append(lag)
        if len(chosen) >= top:
            break
    return chosen


def estimate_window(app, mic, *, rate=RATE, taps=48, max_lag_ms=80, ridge=0.01):
    a = np.asarray(app, dtype=np.float64)
    m = np.asarray(mic, dtype=np.float64)
    if a.ndim != 1 or m.ndim != 1 or len(a) != len(m) or len(a) < 8*rate//10:
        raise ValueError('Invalid or too short audio window')
    if not np.isfinite(a).all() or not np.isfinite(m).all():
        raise ValueError('Nonfinite audio')
    if not (1000 <= rate <= 48000 and 1 <= taps <= 128 and 0 < max_lag_ms <= 250 and ridge > 0):
        raise ValueError('Invalid model parameters')
    a, m = a - a.mean(), m - m.mean()
    split = len(a)//2
    guard = round(max_lag_ms*rate/1000) + taps
    train_a, train_m = a[:split], m[:split]
    if np.sqrt(np.mean(train_a**2)) < 1e-4 or np.sqrt(np.mean(train_m**2)) < 1e-4:
        return {'classification':'uncertain','reason':'insufficient_training_signal','heldout_r2':None,'lag_ms':None,'residual_rms':None}
    candidates = _candidate_lags(train_a, train_m, rate, max_lag_ms)
    # Select delay on training data only; test samples never influence selection.
    best = None
    for lag in candidates:
        X = _reference_matrix(a, lag, taps)
        train = slice(guard, split-guard)
        if train.stop <= train.start:
            raise ValueError('Window too short for guard')
        xt = X[train]
        yt = m[train]
        gram = xt.T @ xt
        scale = float(np.trace(gram)/taps)
        coef = solve(gram + (ridge*max(scale, 1e-10))*np.eye(taps), xt.T @ yt, assume_a='pos', check_finite=False)
        error = float(np.mean((yt - xt @ coef)**2))
        if best is None or error < best[0]:
            best = (error, lag, coef, X)
    _, lag, coef, X = best
    # Exclude the split boundary to avoid FIR edge effects.
    test = slice(split+guard, len(a)-guard)
    y, prediction = m[test], X[test] @ coef
    if len(y) < rate//5:
        raise ValueError('Insufficient held-out data')
    baseline = float(np.mean((y - np.mean(train_m))**2))
    residual = y - prediction
    mse = float(np.mean(residual**2))
    r2 = 1 - mse / max(baseline, 1e-12)
    # This is echo explainability only, never proof that local speech is absent.
    classification = 'likely_remote_leakage' if r2 >= .70 and baseline > 1e-8 else 'uncertain'
    return {'classification':classification,
            'reason':'heldout_echo_explainability_local_speech_not_excluded' if classification != 'uncertain' else 'insufficient_echo_explainability',
            'heldout_r2':round(r2,5), 'lag_ms':round(lag*1000/rate,3),
            'residual_rms':round(math.sqrt(mse),7),
            'microphone_rms':round(math.sqrt(float(np.mean(y*y))),7),
            'train_fraction':0.5,'filter_taps':taps}


def analyze(app_path, mic_path, *, start=600., end=620., window=2.):
    import wave
    with wave.open(str(app_path),'rb') as wa, wave.open(str(mic_path),'rb') as wm:
        for w in (wa,wm):
            if (w.getnchannels(),w.getsampwidth(),w.getcomptype()) != (1,2,'NONE'):
                raise ValueError('Expected mono PCM16 WAV')
        if wa.getframerate() != wm.getframerate():
            raise ValueError('Sample rates differ')
        source_rate = wa.getframerate()
        duration = min(wa.getnframes(),wm.getnframes())/source_rate
    if not all(math.isfinite(v) for v in (start,end,window)) or not 0 <= start < end <= duration or window < 1:
        raise ValueError('Invalid interval')
    count = round((end-start)/window)
    if count < 1 or count > 40 or abs(count*window-(end-start)) > 1e-6:
        raise ValueError('Require 1-40 complete windows')
    windows = []
    for i in range(count):
        left, right = start+i*window, start+(i+1)*window
        a, ar = read_pcm16_window(app_path,left,right)
        m, mr = read_pcm16_window(mic_path,left,right)
        if ar != mr:
            raise ValueError('Rate mismatch')
        g = math.gcd(ar,RATE)
        a, m = resample_poly(a,RATE//g,ar//g), resample_poly(m,RATE//g,mr//g)
        windows.append({'start_seconds':round(left,6),'end_seconds':round(right,6),**estimate_window(a,m)})
    from collections import Counter
    return {'schema_version':VERSION,'analysis_rate':RATE,'interval_seconds':[start,end],
            'window_seconds':window,'source_sha256':{'application':_sha(app_path),'microphone':_sha(mic_path)},
            'windows':windows,'counts':dict(sorted(Counter(w['classification'] for w in windows).items())),
            'limitations':'Exploratory train/held-out FIR echo explainability. Not calibrated VAD, echo cancellation, source separation, local speech identification, or speaker diarization. No verified cross-track synchronization; lags are relative to file starts. Strong explainability does not exclude overlapping local speech.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session_dir',type=Path)
    parser.add_argument('--start',type=float,default=600.)
    parser.add_argument('--end',type=float,default=620.)
    parser.add_argument('--window',type=float,default=2.)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args(argv)
    root = args.session_dir.expanduser().resolve(strict=True)
    if not root.is_dir() or (root/'audio').is_symlink():
        parser.error('Invalid session')
    dest = args.output.expanduser().absolute()
    if dest == root or root in dest.parents or dest.is_symlink():
        parser.error('Output must be outside session')
    report = analyze(root/'audio/application.wav',root/'audio/microphone.wav',start=args.start,end=args.end,window=args.window)
    report['session_id'] = root.name
    try:
        with dest.open('x',encoding='utf-8') as stream:
            json.dump(report,stream,indent=2,sort_keys=True,allow_nan=False)
            stream.write('\n')
    except FileExistsError:
        parser.error('Refusing existing output')
    print(json.dumps({'output':str(dest),'counts':report['counts']},sort_keys=True))


if __name__ == '__main__':
    main()
