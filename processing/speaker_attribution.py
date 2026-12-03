"""Pure, source-aware, deterministic anonymous speaker attribution.

No filesystem access, model execution, or mutation of caller inputs.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class AttributionThresholds:
    min_coverage: float = 0.60
    min_dominance: float = 0.75
    max_mixed_overlap_seconds: float = 0.0

    def __post_init__(self):
        for name in ("min_coverage", "min_dominance"):
            value = getattr(self, name)
            if type(value) not in (float, int) or not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError(f"Invalid {name}")
        value = self.max_mixed_overlap_seconds
        if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
            raise ValueError("Invalid max_mixed_overlap_seconds")


def _interval(start, end):
    return (type(start) in (int, float) and type(end) in (int, float)
            and math.isfinite(start) and math.isfinite(end)
            and start >= 0 and end > start)


def union_duration(intervals):
    """Return the length of a union of valid half-open intervals."""
    merged = []
    for start, end in sorted(intervals):
        if not _interval(start, end):
            raise ValueError("Invalid interval")
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return sum(end - start for start, end in merged)


def _simultaneous_duration(speaker_intervals):
    """Duration where at least two distinct speakers are active."""
    events = []
    for speaker, intervals in speaker_intervals.items():
        for start, end in intervals:
            events.append((start, 1, speaker))
            events.append((end, -1, speaker))
    events.sort(key=lambda item: (item[0], item[1], item[2]))
    active = Counter()
    previous = None
    total = 0.0
    for time, delta, speaker in events:
        if previous is not None and time > previous and len(active) >= 2:
            total += time - previous
        active[speaker] += delta
        if active[speaker] == 0:
            del active[speaker]
        previous = time
    return total


def _validate_turns(turns):
    if not isinstance(turns, list):
        raise ValueError("Diarization turns must be a list")
    validated = []
    for index, turn in enumerate(turns):
        if not isinstance(turn, Mapping):
            raise ValueError(f"Invalid turn {index}")
        speaker, source = turn.get("speaker"), turn.get("source")
        if not isinstance(speaker, str) or not speaker or not isinstance(source, str) or not source:
            raise ValueError(f"Invalid turn identity {index}")
        start, end = turn.get("start_seconds"), turn.get("end_seconds")
        if not _interval(start, end):
            raise ValueError(f"Invalid turn interval {index}")
        validated.append((source, speaker, start, end, index))
    return validated


def attribute_segments(transcript, diarization, reviewed_clusters, mixed_clusters,
                       thresholds=None):
    """Return evidence and classifications; never modify source objects.

    Transcript must have ``segments``. Diarization must have ``speaker_turns``;
    each turn must carry a ``source`` matching the transcript source identifier.
    Invalid transcript intervals are classified, not silently discarded.
    """
    if thresholds is None:
        thresholds = AttributionThresholds()
    if not isinstance(thresholds, AttributionThresholds):
        raise ValueError("Invalid thresholds")
    if not isinstance(transcript, Mapping) or not isinstance(transcript.get("segments"), list):
        raise ValueError("Invalid transcript")
    if not isinstance(diarization, Mapping):
        raise ValueError("Invalid diarization")
    reviewed = _speaker_set(reviewed_clusters, "reviewed")
    mixed = _speaker_set(mixed_clusters, "mixed")
    if reviewed & mixed:
        raise ValueError("Reviewed and mixed clusters overlap")
    turns = _validate_turns(diarization.get("speaker_turns"))
    by_source = defaultdict(list)
    for source, speaker, start, end, index in turns:
        by_source[source].append((speaker, start, end, index))
    results = []
    seen = set()
    for segment in transcript["segments"]:
        if not isinstance(segment, Mapping):
            raise ValueError("Invalid transcript segment")
        segment_id, source = segment.get("id"), segment.get("source")
        if not isinstance(segment_id, str) or not segment_id or segment_id in seen:
            raise ValueError("Missing or duplicate segment ID")
        seen.add(segment_id)
        if not isinstance(source, str) or not source:
            raise ValueError("Invalid segment source")
        start, end = segment.get("start_seconds"), segment.get("end_seconds")
        entry = {"segment_id": segment_id, "source": source,
                 "start_seconds": start, "end_seconds": end,
                 "speaker": None, "status": "unresolved", "reasons": [],
                 "coverage": 0.0, "dominance": 0.0,
                 "speaker_evidence_seconds": {}, "competing_speaker_seconds": 0.0,
                 "mixed_overlap_seconds": 0.0, "simultaneous_speech_seconds": 0.0,
                 "turn_indices": []}
        if not _interval(start, end):
            entry["status"] = "invalid"
            entry["reasons"] = ["invalid_segment_interval"]
            results.append(entry)
            continue
        if source not in by_source:
            entry["reasons"] = ["no_source_diarization"]
            results.append(entry)
            continue
        intervals = defaultdict(list)
        indices = []
        for speaker, tstart, tend, index in by_source[source]:
            left, right = max(start, tstart), min(end, tend)
            if right > left:
                intervals[speaker].append((left, right))
                indices.append(index)
        entry["turn_indices"] = sorted(indices)
        evidence = {speaker: union_duration(intervals[speaker]) for speaker in sorted(intervals)}
        entry["speaker_evidence_seconds"] = evidence
        entry["simultaneous_speech_seconds"] = _simultaneous_duration(intervals)
        mixed_intervals = [item for speaker in mixed for item in intervals.get(speaker, [])]
        entry["mixed_overlap_seconds"] = union_duration(mixed_intervals)
        supported = {s: evidence[s] for s in sorted(evidence) if s in reviewed}
        if not supported:
            entry["reasons"] = ["no_reviewed_speaker_evidence"]
            results.append(entry)
            continue
        winner = min(supported, key=lambda s: (-supported[s], s))
        dominant = supported[winner]
        competing = sum(v for s, v in supported.items() if s != winner)
        entry["competing_speaker_seconds"] = competing
        entry["coverage"] = dominant / (end - start)
        entry["dominance"] = dominant / (dominant + competing)
        reasons = []
        if entry["coverage"] < thresholds.min_coverage:
            reasons.append("insufficient_coverage")
        if entry["dominance"] < thresholds.min_dominance:
            reasons.append("competing_speaker_evidence")
        if entry["mixed_overlap_seconds"] > thresholds.max_mixed_overlap_seconds:
            reasons.append("mixed_cluster_overlap")
        entry["reasons"] = reasons
        if reasons:
            entry["status"] = "ambiguous"
        else:
            entry["status"] = "candidate"
            entry["speaker"] = winner
        results.append(entry)
    return {"schema_version": 1, "thresholds": {
        "min_coverage": thresholds.min_coverage,
        "min_dominance": thresholds.min_dominance,
        "max_mixed_overlap_seconds": thresholds.max_mixed_overlap_seconds},
        "reviewed_clusters": sorted(reviewed), "mixed_clusters": sorted(mixed),
        "attributions": results}


def _speaker_set(value, name):
    if not isinstance(value, (set, frozenset, list, tuple)):
        raise ValueError(f"Invalid {name} clusters")
    if any(not isinstance(s, str) or not s for s in value):
        raise ValueError(f"Invalid {name} cluster identity")
    if len(set(value)) != len(value):
        raise ValueError(f"Duplicate {name} cluster")
    return set(value)
