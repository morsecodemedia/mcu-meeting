"""Pure, deterministic human-reviewed speaker resolution (no I/O)."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
import math

SCHEMA_VERSION = 1
UNRESOLVED_FINDING_TYPES = frozenset({"boundary_spanning", "timing_out_of_bounds"})
KNOWN_FINDING_TYPES = UNRESOLVED_FINDING_TYPES | {"context_only"}
ATTRIBUTION_STATUSES = frozenset({"candidate", "ambiguous", "unresolved", "invalid"})


def _interval(start, end):
    return (type(start) in (int, float) and type(end) in (int, float)
            and math.isfinite(start) and math.isfinite(end)
            and start >= 0 and end > start)


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def resolve_speakers(transcript, attribution, identity_map, *, session_id, findings=None):
    """Return a named *candidate* view, never altering inputs.

    Identity map schema: {schema_version: 1, session_id, source,
    review_method: 'human_listening', speakers: {cluster: {name, role}}}.
    Findings are the original assembly findings, not reconciliation decisions.
    """
    if not _nonempty(session_id):
        raise ValueError("Invalid session ID")
    if not isinstance(transcript, Mapping) or not isinstance(transcript.get("segments"), list):
        raise ValueError("Invalid transcript")
    if not isinstance(attribution, Mapping) or attribution.get("schema_version") != 1 or not isinstance(attribution.get("attributions"), list):
        raise ValueError("Invalid attribution")
    if not isinstance(identity_map, Mapping) or identity_map.get("schema_version") != 1:
        raise ValueError("Invalid identity map")
    if identity_map.get("session_id") != session_id or identity_map.get("review_method") != "human_listening":
        raise ValueError("Identity map session or review mismatch")
    source = identity_map.get("source")
    if not _nonempty(source):
        raise ValueError("Invalid identity map source")
    speakers = identity_map.get("speakers")
    if not isinstance(speakers, Mapping) or not speakers:
        raise ValueError("Invalid speaker map")
    reviewed = attribution.get("reviewed_clusters")
    mixed = attribution.get("mixed_clusters")
    if not isinstance(reviewed, list) or not isinstance(mixed, list) or len(set(reviewed)) != len(reviewed) or len(set(mixed)) != len(mixed) or set(reviewed) & set(mixed):
        raise ValueError("Invalid reviewed cluster sets")
    if any(not _nonempty(s) for s in reviewed + mixed):
        raise ValueError("Invalid cluster label")
    if not set(speakers).issubset(set(reviewed)):
        raise ValueError("Unknown or unreviewed mapped cluster")
    names = set()
    for cluster, person in speakers.items():
        if not _nonempty(cluster) or not isinstance(person, Mapping) or set(person) != {"name", "role"}:
            raise ValueError("Invalid speaker identity")
        name, role = person["name"], person["role"]
        if not _nonempty(name) or not _nonempty(role):
            raise ValueError("Invalid name or role")
        normalized = name.strip().casefold()
        if normalized in names:
            raise ValueError("Duplicate named identity")
        names.add(normalized)

    segments = transcript["segments"]
    records = attribution["attributions"]
    if len(segments) != len(records):
        raise ValueError("Attribution length mismatch")
    by_id = {}
    for record in records:
        if not isinstance(record, Mapping) or not _nonempty(record.get("segment_id")) or record["segment_id"] in by_id:
            raise ValueError("Invalid or duplicate attribution ID")
        by_id[record["segment_id"]] = record
    if findings is None:
        findings = transcript.get("findings", [])
    if not isinstance(findings, list):
        raise ValueError("Invalid findings")
    impacted = {}
    for index, finding in enumerate(findings):
        if not isinstance(finding, Mapping) or finding.get("type") not in KNOWN_FINDING_TYPES:
            raise ValueError("Invalid finding")
        if finding["type"] == "context_only":
            continue
        evidence = finding.get("segment")
        if not isinstance(evidence, Mapping) or not _nonempty(evidence.get("source")) or not _interval(evidence.get("start_seconds"), evidence.get("end_seconds")):
            raise ValueError("Invalid finding interval")
        impacted[index] = evidence

    output = []
    seen = set()
    for segment in segments:
        if not isinstance(segment, Mapping) or not _nonempty(segment.get("id")) or segment["id"] in seen or not _nonempty(segment.get("source")):
            raise ValueError("Invalid or duplicate transcript segment")
        seen.add(segment["id"])
        record = by_id.get(segment["id"])
        if record is None or record.get("source") != segment["source"] or record.get("start_seconds") != segment.get("start_seconds") or record.get("end_seconds") != segment.get("end_seconds"):
            raise ValueError("Attribution/transcript mismatch")
        status = record.get("status")
        cluster = record.get("speaker")
        if status not in ATTRIBUTION_STATUSES or (status == "candidate" and (not _nonempty(cluster) or cluster not in reviewed)) or (status != "candidate" and cluster is not None):
            raise ValueError("Invalid attribution status or cluster")
        start, end = segment.get("start_seconds"), segment.get("end_seconds")
        valid = _interval(start, end)
        if status == "invalid" and valid or status != "invalid" and not valid:
            raise ValueError("Attribution interval status mismatch")
        hits = []
        if valid:
            hits = [i for i, evidence in impacted.items()
                    if evidence["source"] == segment["source"]
                    and start < evidence["end_seconds"] and end > evidence["start_seconds"]]
        name = role = None
        reasons = []
        if status == "candidate":
            if hits:
                resolved_status = "needs_review"
                reasons.append("reconciliation_overlap")
            elif segment["source"] != source:
                resolved_status = "unresolved"
                reasons.append("identity_source_mismatch")
            elif cluster not in speakers:
                resolved_status = "unresolved"
                reasons.append("identity_not_mapped")
            else:
                resolved_status = "named_candidate"
                name = speakers[cluster]["name"]
                role = speakers[cluster]["role"]
        else:
            resolved_status = status
        output.append({
            "segment": deepcopy(dict(segment)),
            "segment_id": segment["id"],
            "source": segment["source"],
            "anonymous_speaker": cluster,
            "speaker_name": name,
            "speaker_role": role,
            "status": resolved_status,
            "reasons": reasons,
            "reconciliation_finding_indices": hits,
            "attribution": deepcopy(dict(record)),
        })
    if set(by_id) != seen:
        raise ValueError("Unexpected attribution segment IDs")
    return {"schema_version": SCHEMA_VERSION, "session_id": session_id,
            "identity_source": source, "review_method": "human_listening",
            "resolved_segments": output}
