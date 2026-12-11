"""Read-only, bounded Teams cross-track delay diagnostics (experimental).

Positive lag means microphone samples occur later than application samples.
The returned lag is NOT a physical speaker-to-microphone propagation estimate.
Requires numpy and scipy; no source writes or external processes.
"""
from __future__ import annotations

import argparse
import json
import math
import wave
from pathlib import Path

import numpy as np
from scipy.signal import correlate, correlation_lags, resample_poly
from scipy.fft import next_fast_len

VERSION = 1
RATE = 8000
MAX_LAG_MS = 250
MAX_INPUT_SECONDS = 60


def read_pcm16_window(path, start, end):
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end
            and end - start <= MAX_INPUT_SECONDS):
        raise ValueError('Invalid or oversized interval')
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Unsafe audio file')
    with wave.open(str(path), 'rb') as wav:
        rate = wav.getframerate()
        if (wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (1, 2, 'NONE'):
            raise ValueError('Expected mono uncompressed PCM16 WAV')
        if rate < 1 or rate > 192000:
            raise ValueError('Invalid sample rate')
        first, last = round(start * rate), round(end * rate)
        if last <= first or last > wav.getnframes():
            raise ValueError('Window exceeds recording')
        wav.setpos(first)
        raw = wav.readframes(last-first)
        if len(raw) != (last-first)*2:
            raise ValueError('Truncated audio')
    return np.frombuffer(raw, dtype='<i2').astype(np.float64) / 32768.0, rate


def resample(x, source_rate, target_rate=RATE):
    """Polyphase FIR anti-alias filtering before rate reduction."""
    if not 1 <= source_rate <= 192000 or not 1 <= target_rate <= 192000:
        raise ValueError('Invalid rate')
    g = math.gcd(source_rate, target_rate)
    return resample_poly(np.asarray(x, dtype=np.float64), target_rate//g, source_rate//g)


def _peaks(values, lags, rate, exclusion_ms=10):
    if not np.all(np.isfinite(values)) or len(values) == 0:
        raise ValueError('Nonfinite correlation')
    magnitude = np.abs(values)
    i = int(np.argmax(magnitude))
    exclusion = max(1, round(exclusion_ms * rate / 1000))
    other = magnitude[np.abs(lags-lags[i]) > exclusion]
    runner_up = float(np.max(other)) if len(other) else 0.0
    return {'lag_ms': round(float(lags[i])*1000/rate, 3),
            'peak': round(float(values[i]), 5),
            'absolute_peak': round(float(magnitude[i]), 5),
            'runner_up': round(runner_up, 5),
            'margin': round(float(magnitude[i])-runner_up, 5),
            'polarity': 'positive' if values[i] >= 0 else 'negative'}


def estimate_pair(app, mic, *, rate=RATE, max_lag_ms=MAX_LAG_MS):
    """Compare NCC and GCC-PHAT, with identical lag sign and peak policy.

    These are diagnostic peaks; neither algorithm independently verifies echo.
    """
    app, mic = np.asarray(app, dtype=np.float64), np.asarray(mic, dtype=np.float64)
    if (app.ndim != 1 or mic.ndim != 1 or len(app) != len(mic)
            or len(app) < 100 or not np.all(np.isfinite(app))
            or not np.all(np.isfinite(mic)) or rate <= 0):
        raise ValueError('Invalid signals')
    app, mic = app-app.mean(), mic-mic.mean()
    ra = float(np.sqrt(np.mean(app**2)))
    rm = float(np.sqrt(np.mean(mic**2)))
    level = round(20*math.log10(rm/ra), 3) if min(ra, rm) > 1e-10 else None
    if min(ra, rm) < 1e-7:
        return {'status':'insufficient_signal', 'ncc':None, 'gcc_phat':None,
                'agreement_ms':None, 'relative_level_db':level}
    limit = min(round(max_lag_ms*rate/1000), len(app)//3)
    if limit < 1:
        raise ValueError('Invalid lag range')
    # scipy.signal.correlate(mic, app): positive lag = delayed mic.
    c = correlate(mic, app, mode='full', method='fft')
    lags = correlation_lags(len(mic), len(app), mode='full')
    select = np.abs(lags) <= limit
    lag_sel = lags[select]
    # Normalize using only the energy in the actual overlapping portions.
    sq_a, sq_m = np.r_[0., np.cumsum(app*app)], np.r_[0., np.cumsum(mic*mic)]
    norms = np.empty(len(lag_sel))
    n = len(app)
    for i, lag in enumerate(lag_sel):
        if lag >= 0:
            ea, em = sq_a[n-lag], sq_m[n]-sq_m[lag]
        else:
            k = -lag
            ea, em = sq_a[n]-sq_a[k], sq_m[n-k]
        norms[i] = math.sqrt(max(0., ea)*max(0., em))
    ncc = np.divide(c[select], norms, out=np.zeros_like(norms), where=norms>1e-12)
    # Linear (zero-padded) PHAT, not circular cross-correlation.
    fft_n = next_fast_len(2*n-1)
    spectrum = np.fft.rfft(mic, fft_n)*np.conj(np.fft.rfft(app, fft_n))
    phat = spectrum / np.maximum(np.abs(spectrum), 1e-12)
    cc = np.fft.irfft(phat, fft_n)
    gcc = cc[np.mod(lag_sel, fft_n)]
    # Normalize PHAT values to a relative peak scale (not a confidence score).
    gcc = gcc / max(float(np.max(np.abs(gcc))), 1e-12)
    a, b = _peaks(ncc, lag_sel, rate), _peaks(gcc, lag_sel, rate)
    agreement = round(abs(a['lag_ms']-b['lag_ms']), 3)
    # Heuristic gates are intentionally conservative and provisional.
    ncc_ok = a['absolute_peak'] >= .20 and a['margin'] >= .05
    gcc_ok = b['margin'] >= .10
    status = ('agreement_candidate' if ncc_ok and gcc_ok and agreement <= 2.0
              else 'ambiguous_or_disagreeing')
    return {'status':status, 'ncc':a, 'gcc_phat':b, 'agreement_ms':agreement,
            'relative_level_db':level}


def characterize(app_path, mic_path, *, start=600., end=620., window=2., rate=RATE):
    if not all(math.isfinite(v) for v in (start,end,window)) or window <= 0 or end <= start:
        raise ValueError('Invalid analysis interval')
    count = round((end-start)/window)
    if count < 1 or count > 40 or abs(count*window-(end-start)) > 1e-6:
        raise ValueError('Interval must contain 1-40 complete windows')
    records=[]
    for i in range(count):
        a=start+i*window; b=a+window
        x, rx=read_pcm16_window(app_path,a,b)
        y, ry=read_pcm16_window(mic_path,a,b)
        if rx != ry:
            raise ValueError('Source sample rates differ')
        result=estimate_pair(resample(x,rx,rate),resample(y,ry,rate),rate=rate)
        records.append({'start_seconds':round(a,6),'end_seconds':round(b,6),**result})
    accepted=[r for r in records if r['status']=='agreement_candidate']
    lags=[r['gcc_phat']['lag_ms'] for r in accepted]
    spread=(round(float(max(lags)-min(lags)),3) if len(lags)>1 else None)
    return {'schema_version':VERSION, 'interval_seconds':[start,end], 'window_seconds':window,
            'analysis_rate':rate, 'lag_convention':'positive means microphone delayed relative to application',
            'windows':records,
            'summary':{'window_count':count,'agreement_candidates':len(accepted),
                       'ambiguous_or_disagreeing':sum(r['status']=='ambiguous_or_disagreeing' for r in records),
                       'insufficient_signal':sum(r['status']=='insufficient_signal' for r in records),
                       'accepted_gcc_lag_spread_ms':spread,
                       'stable_lag_candidate':len(accepted)>=max(3,math.ceil(.7*count)) and spread is not None and spread<=2.0},
            'limitations':'Exploratory delay estimates, not echo proof or AEC. PHAT peak normalization is relative, not calibrated confidence. Signed peaks and reverberation can produce misleading lags. No speaker decisions.'}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session_dir',type=Path)
    parser.add_argument('--start',type=float,default=600.)
    parser.add_argument('--end',type=float,default=620.)
    parser.add_argument('--window',type=float,default=2.)
    parser.add_argument('--output',type=Path,default=Path('/tmp/mcu-teams-gcc-phat-10F8.json'))
    args=parser.parse_args(argv)
    root=args.session_dir.expanduser().resolve(strict=True)
    if not root.is_dir() or (root/'audio').is_symlink():
        parser.error('Unsafe session directory')
    report=characterize(root/'audio/application.wav',root/'audio/microphone.wav',start=args.start,end=args.end,window=args.window)
    report['session_id']=root.name
    # Never write inside the source session or overwrite an existing report.
    dest=args.output.expanduser().absolute()
    if root == dest or root in dest.parents or dest.is_symlink():
        parser.error('Output must be outside the session')
    try:
        with dest.open('x',encoding='utf-8') as f:
            json.dump(report,f,sort_keys=True,indent=2,allow_nan=False)
            f.write('\n')
    except FileExistsError:
        parser.error('Refusing to overwrite existing report')
    print(json.dumps({'output':str(dest),'summary':report['summary']},sort_keys=True))


if __name__=='__main__':
    main()
