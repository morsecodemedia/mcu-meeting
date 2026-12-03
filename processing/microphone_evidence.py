"""Conservative, pure classification of precomputed cross-track acoustic evidence.

No speech detection or speaker identification is performed by this module.
"""
from __future__ import annotations

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class EvidenceThresholds:
    strong_similarity: float = 0.30
    min_application_rms: float = 0.001
    min_microphone_rms: float = 0.001
    max_absolute_lag_seconds: float = 0.25

    def __post_init__(self):
        for name in ("strong_similarity", "min_application_rms", "min_microphone_rms", "max_absolute_lag_seconds"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"Invalid threshold: {name}")
        if not 0 <= self.strong_similarity <= 1:
            raise ValueError("strong_similarity must be between 0 and 1")
        if self.min_application_rms <= 0 or self.min_microphone_rms <= 0:
            raise ValueError("Minimum RMS thresholds must be positive")
        if self.max_absolute_lag_seconds < 0:
            raise ValueError("Maximum lag must be nonnegative")


def _number(value, label, *, minimum=None, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Invalid {label}")
    number = float(value)
    if minimum is not None and number < minimum:
        raise ValueError(f"Invalid {label}")
    if maximum is not None and number > maximum:
        raise ValueError(f"Invalid {label}")
    return number


def evaluate_microphone_evidence(measurements, thresholds=None):
    """Evaluate measurements without mutation; return a JSON-serializable record.

    Required keys: similarity, lag_seconds (nullable), application_rms,
    microphone_rms, peak_status ('estimated' or 'unknown').
    Optional keys: peak_reason (string or None), source_ref (string or None).
    'unknown' peaks may still support a leakage candidate if their similarity,
    lag, and signal energy meet thresholds. This is not a speech classifier.
    """
    if not isinstance(measurements, dict):
        raise ValueError("Measurements must be a dictionary")
    required = {"similarity", "lag_seconds", "application_rms", "microphone_rms", "peak_status"}
    allowed = required | {"peak_reason", "source_ref"}
    if not required.issubset(measurements) or set(measurements) - allowed:
        raise ValueError("Missing or unexpected measurement fields")
    if thresholds is None:
        thresholds = EvidenceThresholds()
    if not isinstance(thresholds, EvidenceThresholds):
        raise ValueError("Invalid thresholds")

    similarity = _number(measurements["similarity"], "similarity", minimum=0, maximum=1)
    app_rms = _number(measurements["application_rms"], "application_rms", minimum=0)
    mic_rms = _number(measurements["microphone_rms"], "microphone_rms", minimum=0)
    lag = measurements["lag_seconds"]
    if lag is not None:
        lag = _number(lag, "lag_seconds")
    peak_status = measurements["peak_status"]
    if peak_status not in ("estimated", "unknown"):
        raise ValueError("Invalid peak_status")
    reason = measurements.get("peak_reason")
    if reason is not None and (not isinstance(reason, str) or not reason):
        raise ValueError("Invalid peak_reason")
    source_ref = measurements.get("source_ref")
    if source_ref is not None and (not isinstance(source_ref, str) or not source_ref):
        raise ValueError("Invalid source_ref")

    reasons = []
    if app_rms < thresholds.min_application_rms:
        reasons.append("insufficient_application_energy")
    if mic_rms < thresholds.min_microphone_rms:
        reasons.append("insufficient_microphone_energy")
    if similarity < thresholds.strong_similarity:
        reasons.append("insufficient_similarity")
    if lag is None:
        reasons.append("missing_lag")
    elif abs(lag) > thresholds.max_absolute_lag_seconds:
        reasons.append("lag_out_of_bounds")
    if peak_status == "unknown":
        reasons.append("ambiguous_peak_quality")

    # Ambiguous peak quality is retained as a warning, not an automatic veto.
    blocking = [r for r in reasons if r != "ambiguous_peak_quality"]
    status = "remote_leakage_candidate" if not blocking else "mixed_or_uncertain"
    return {
        "schema_version": 1,
        "classification": status,
        "reasons": reasons,
        "measurements": {
            "similarity": similarity,
            "lag_seconds": lag,
            "application_rms": app_rms,
            "microphone_rms": mic_rms,
            "peak_status": peak_status,
            "peak_reason": reason,
            "source_ref": source_ref,
        },
        "thresholds": {
            "strong_similarity": thresholds.strong_similarity,
            "min_application_rms": thresholds.min_application_rms,
            "min_microphone_rms": thresholds.min_microphone_rms,
            "max_absolute_lag_seconds": thresholds.max_absolute_lag_seconds,
        },
    }
