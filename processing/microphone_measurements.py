"""Bounded, conservative cross-track measurement adapter (1.7B.10E.1).

No file I/O, speech detection, or speaker identification.
"""
from __future__ import annotations

import math
import numpy as np

from processing.alignment import estimate_offset, peak_quality
from processing.microphone_evidence import evaluate_microphone_evidence

MAX_WINDOW_SECONDS = 12.0
MAX_SAMPLE_RATE = 192000


def _samples(value, label):
    try:
        samples = np.asarray(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid {label}") from exc
    if samples.ndim != 1 or samples.dtype.kind not in "iuf" or len(samples) < 2:
        raise ValueError(f"{label} must be a mono numeric array with at least two samples")
    samples = samples.astype(np.float64, copy=True)
    if not np.all(np.isfinite(samples)):
        raise ValueError(f"Nonfinite {label}")
    return samples


def measure_microphone_window(application_samples, microphone_samples, sample_rate,
                              *, max_lag_seconds=0.25, source_ref=None):
    """Return {'measurements', 'evaluation', 'diagnostics'} for matched windows.

    Lag is usable only if BOTH estimators report 'estimated' and agree to
    within one sample. Any unknown/ambiguous peak forces lag=None.
    """
    if (isinstance(sample_rate, (bool, np.bool_)) or
            not isinstance(sample_rate, (int, float)) or
            not math.isfinite(sample_rate) or
            not 0 < sample_rate <= MAX_SAMPLE_RATE):
        raise ValueError("Invalid sample rate")
    if (isinstance(max_lag_seconds, bool) or
            not isinstance(max_lag_seconds, (int, float)) or
            not math.isfinite(max_lag_seconds) or
            not 0 < max_lag_seconds <= 0.25):
        raise ValueError("Invalid lag range")
    if source_ref is not None and (not isinstance(source_ref, str) or not source_ref):
        raise ValueError("Invalid source reference")

    application = _samples(application_samples, "application samples")
    microphone = _samples(microphone_samples, "microphone samples")
    if len(application) != len(microphone):
        raise ValueError("Matched windows must have identical sample counts")
    duration = len(application) / float(sample_rate)
    if duration > MAX_WINDOW_SECONDS:
        raise ValueError("Audio window exceeds maximum duration")

    app_rms = float(np.sqrt(np.mean(application * application)))
    mic_rms = float(np.sqrt(np.mean(microphone * microphone)))
    offset = estimate_offset(application, microphone, sample_rate,
                             max_lag_seconds=max_lag_seconds)
    peak = peak_quality(application, microphone, sample_rate,
                        max_lag_seconds=max_lag_seconds)
    if not isinstance(offset, dict) or offset.get("status") not in ("estimated", "unknown"):
        raise ValueError("Invalid offset result")
    if not isinstance(peak, dict) or peak.get("status") not in ("estimated", "unknown"):
        raise ValueError("Invalid peak result")

    # A measured weak correlation remains useful evidence, but is not a lag.
    similarity = offset.get("similarity", peak.get("similarity", 0.0))
    if (isinstance(similarity, bool) or not isinstance(similarity, (int, float)) or
            not math.isfinite(similarity) or not 0 <= similarity <= 1):
        raise ValueError("Invalid correlation similarity")

    usable = offset["status"] == "estimated" and peak["status"] == "estimated"
    if usable:
        a = offset.get("offset_seconds")
        b = peak.get("lag_seconds")
        if (isinstance(a, bool) or isinstance(b, bool) or
                not isinstance(a, (int, float)) or not isinstance(b, (int, float)) or
                not math.isfinite(a) or not math.isfinite(b)):
            usable = False
        elif abs(a - b) > 1 / float(sample_rate) + 1e-12:
            usable = False
    lag = float(offset["offset_seconds"]) if usable else None
    reason = None
    if not usable:
        if peak["status"] == "unknown":
            reason = peak.get("reason") or "peak_unavailable"
        elif offset["status"] == "unknown":
            reason = offset.get("reason") or "offset_unavailable"
        else:
            reason = "inconsistent_lag_estimates"
    measurements = {
        "similarity": float(similarity),
        "lag_seconds": lag,
        "application_rms": app_rms,
        "microphone_rms": mic_rms,
        "peak_status": "estimated" if usable else "unknown",
        "peak_reason": reason,
        "source_ref": source_ref,
    }
    evaluation = evaluate_microphone_evidence(measurements)
    if not usable and evaluation["classification"] != "mixed_or_uncertain":
        raise AssertionError("Uncertain alignment cannot become leakage candidate")
    return {
        "schema_version": 1,
        "measurements": measurements,
        "evaluation": evaluation,
        "diagnostics": {
            "duration_seconds": duration,
            "sample_rate": float(sample_rate),
            "offset_status": offset["status"],
            "peak_status": peak["status"],
            "offset_reason": offset.get("reason"),
            "peak_reason": peak.get("reason"),
            "lag_usable": usable,
        },
    }
