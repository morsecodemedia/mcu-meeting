"""Read-only semantic enrichment of verified cross-source candidate manifests.

This is a diagnostic review view, not a reconciliation decision or publication.
"""
from __future__ import annotations

from collections import Counter

from processing.reconciliation_context_evidence import evaluate_context_evidence
from processing.reconciliation_review_manifest import build_review_manifest

PRIORITY = {
    "potential_meaning_conflict": 0,
    "insufficient_alignment": 1,
    "unmatched_context_difference": 2,
    "shared_phrase_consistent": 3,
}


def build_semantic_review(manifest, segments):
    """Return a deterministic prioritized diagnostic view, never mutate inputs.

    Rebuilding the source manifest checks IDs, pair ownership, timing, scoring,
    and classification against the supplied immutable assembly segments.
    """
    if not isinstance(manifest, dict) or not isinstance(segments, list):
        raise ValueError("Expected manifest mapping and segment list")
    fingerprint = manifest.get("assembly_fingerprint")
    # Exact equality prevents accepting omitted/added/tampered candidates or
    # mismatched upstream scoring metadata, including unknown extra fields.
    expected = build_review_manifest(fingerprint, segments)
    if manifest != expected:
        raise ValueError("Candidate manifest differs from recomputed evidence")
    by_id = {segment["id"]: segment for segment in segments}
    records = []
    counts = Counter()
    for window in manifest["windows"]:
        for candidate in window["candidates"]:
            app = by_id[candidate["application_segment_id"]]
            mic = by_id[candidate["microphone_segment_id"]]
            context = evaluate_context_evidence(app["text"], mic["text"])
            status = context["classification"]
            if status not in PRIORITY:
                raise ValueError("Unexpected context classification")
            counts[status] += 1
            records.append({
                "candidate_id": candidate["candidate_id"],
                "window_index": window["window_index"],
                "application_segment_id": app["id"],
                "microphone_segment_id": mic["id"],
                "original_classification": candidate["classification"],
                "review_priority": PRIORITY[status] + 1,
                "contextual_classification": status,
                "semantic_evidence": context,
            })
    if len(records) != manifest["candidate_count"]:
        raise ValueError("Candidate count mismatch")
    records.sort(key=lambda item: (item["review_priority"], item["window_index"], item["candidate_id"]))
    return {
        "schema_version": 1,
        "assembly_fingerprint": fingerprint,
        "candidate_identity_version": manifest["candidate_identity_version"],
        "scoring_algorithm_version": manifest["scoring_algorithm_version"],
        "candidate_count": len(records),
        "contextual_counts": {key: counts[key] for key in PRIORITY},
        "priority_policy": "lexical_review_priority_v1",
        "records": records,
        "limitations": (
            "Review prioritization only; lexical context is not semantic entailment. "
            "No duplicate verdict, transcript rewriting, acoustic verification, or publication."
        ),
    }
