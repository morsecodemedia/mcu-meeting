"""Deterministic temporal/classification stratified human review suggestions.

This module selects metadata only; it never infers human labels or reads audio.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import math

METHOD = "classification_temporal_stratified_v1"


def _number(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"Invalid {label}")
    return float(value)


def review_manifest_temporal(report, *, count=20, bins=5):
    """Select up to count unique windows across equal-duration temporal bins.

    Per-bin quotas are allocated evenly, with remainder to earlier bins. Within
    each bin, classes are round-robin sampled from evenly spaced chronological
    positions; unused capacity is filled from remaining candidates. Shortages
    are explicitly reported. Input report is never modified.
    """
    if not isinstance(report, dict) or not isinstance(report.get("windows"), list):
        raise ValueError("Invalid report")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValueError("Invalid count")
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValueError("Invalid bins")
    if not isinstance(report.get("source_sha256"), dict):
        raise ValueError("Missing source hashes")
    hashes = report["source_sha256"]
    for source in ("application", "microphone"):
        digest = hashes.get(source)
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError(f"Invalid {source} SHA-256")
    rows = report["windows"]
    if not rows:
        raise ValueError("No windows")
    seen = set()
    validated = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Invalid window")
        wid = row.get("id")
        if not isinstance(wid, str) or not wid or wid in seen:
            raise ValueError("Missing or duplicate window ID")
        seen.add(wid)
        start = _number(row.get("start_seconds"), "start_seconds")
        end = _number(row.get("end_seconds"), "end_seconds")
        if start < 0 or end <= start:
            raise ValueError("Invalid interval")
        try:
            classification = row["result"]["evaluation"]["classification"]
        except (KeyError, TypeError) as exc:
            raise ValueError("Missing acoustic classification") from exc
        if classification not in ("remote_leakage_candidate", "mixed_or_uncertain"):
            raise ValueError("Unknown acoustic classification")
        validated.append((start, end, wid, classification))
    validated.sort(key=lambda r: (r[0], r[1], r[2]))
    origin = min(r[0] for r in validated)
    horizon = max(r[1] for r in validated)
    span = horizon - origin
    target = min(count, len(validated))
    quotas = [target // bins + (1 if i < target % bins else 0) for i in range(bins)]
    groups = [[] for _ in range(bins)]
    for row in validated:
        midpoint = (row[0] + row[1]) / 2
        index = min(bins - 1, int((midpoint - origin) / span * bins))
        groups[index].append(row)

    selected = []
    selected_ids = set()
    per_bin = []
    limitations = []
    for i, (pool, quota) in enumerate(zip(groups, quotas)):
        by_class = {}
        for row in pool:
            by_class.setdefault(row[3], []).append(row)
        classes = sorted(by_class)
        # Spread selection across the bin rather than always taking the first.
        # Evenly spaced candidate ranks are generated independently by class.
        queues = {}
        for cls in classes:
            values = by_class[cls]
            # Center-first balanced permutation of chronological positions.
            order = sorted(range(len(values)), key=lambda j: (abs((j + .5) / len(values) - .5), j))
            queues[cls] = [values[j] for j in order]
        chosen = []
        while len(chosen) < quota and any(queues.values()):
            for cls in classes:
                if queues[cls] and len(chosen) < quota:
                    chosen.append(queues[cls].pop(0))
        for row in chosen:
            selected.append((i, row))
            selected_ids.add(row[2])
        if len(chosen) < quota:
            limitations.append(f"bin_{i}_shortfall:{quota-len(chosen)}")
        if len(by_class) < 2:
            limitations.append(f"bin_{i}_single_or_no_class")
        per_bin.append({"index": i, "start_seconds": round(origin + span*i/bins, 6),
                        "end_seconds": round(origin + span*(i+1)/bins, 6),
                        "target": quota, "available": len(pool), "selected": len(chosen),
                        "available_classes": dict(sorted(Counter(r[3] for r in pool).items()))})
    # Redistribute unfilled quotas across remaining windows, preferring bins
    # with the lowest selected/available fraction, then chronological ID.
    remaining = [(i, row) for i, pool in enumerate(groups) for row in pool if row[2] not in selected_ids]
    while len(selected) < target and remaining:
        counts = Counter(i for i, _ in selected)
        remaining.sort(key=lambda item: (counts[item[0]] / max(1, len(groups[item[0]])), item[1][0], item[1][2]))
        item = remaining.pop(0)
        selected.append(item)
        selected_ids.add(item[1][2])
    for entry in per_bin:
        entry["selected"] = sum(i == entry["index"] for i, _ in selected)
    selected.sort(key=lambda pair: (pair[1][0], pair[1][1], pair[1][2]))
    return {"schema_version": 1, "session_id": report.get("session_id"),
            "source_sha256": deepcopy(hashes), "selection_method": METHOD,
            "selection_parameters": {"requested_count": count, "bins": bins},
            "coverage": {"start_seconds": origin, "end_seconds": horizon,
                         "bins": per_bin, "selected_count": len(selected)},
            "limitations": ["Acoustic strata are not human ground truth", *limitations],
            "windows": [{"id": row[2], "start_seconds": row[0], "end_seconds": row[1],
                         "acoustic_classification": row[3], "human_review": None}
                        for _, row in selected]}
