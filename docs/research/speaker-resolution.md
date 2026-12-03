# MCU Meeting — Human-reviewed speaker resolution (1.7B.10D.3B)

## Status and scope

Pure Python resolution, no model inference or filesystem access. Produces a **provisional named view**; does not publish, rewrite, or change session state. A human-reviewed cluster identity does not verify each diarization turn or transcript attribution.

## API

`resolve_speakers(transcript, attribution, identity_map, *, session_id, findings=None)`

- `transcript`: immutable assembly-shaped dictionary with `segments` containing unique `id`, `source`, `start_seconds`, `end_seconds`, and original text; optional `findings`.
- `attribution`: output of `attribute_segments`, schema version 1, including one record per segment, reviewed and mixed cluster lists. The resolver checks matching segment IDs, source and exact timestamps.
- `identity_map`: schema version 1 with `session_id`, `source`, `review_method: "human_listening"`, and `speakers: {"SPEAKER_00": {"name": "...", "role": "..."}}`. All mapped clusters must be in the reviewed set. Duplicate names (case-insensitive, trimmed), unknown clusters, and invalid identities are rejected.
- `findings`: original assembly findings, defaults to `transcript["findings"]`. `boundary_spanning` and `timing_out_of_bounds` are unresolved; `context_only` is excluded from blocking.

## Matching and statuses

Reconciliation findings retain source-chunk segment IDs that need not occur in the published assembly. The resolver therefore flags **same-source half-open interval overlap** `[start, end)`, and returns original finding indices. Overlap is a conservative review signal, not proof of duplicated or incorrect text. A finding with no overlapping published segment is retained in the original evidence, not deleted or auto-corrected.

- `candidate` + mapped identity + no reconciliation overlap → `named_candidate`.
- `candidate` + reconciliation overlap → `needs_review`, with no name.
- `candidate` + missing identity or mismatched source → `unresolved`, with no name.
- `ambiguous`, `unresolved`, `invalid` → same status, unnamed.

Every output record retains a deep-copied original segment, anonymous speaker ID when supplied, the original attribution record, and any impacted finding indices. The original transcript, diarization, and attribution are never modified.

## Validation and limitations

Identity map session and source are explicit; the function does not cryptographically bind the map to a published attribution fingerprint. For durable publication, bind the input transcript and attribution checksums, identity-map content, review provenance, algorithm version, and reconciliation evidence to a canonical fingerprint. Validate the immutable assembly and attribution publication before calling this function.

The resolver does not identify microphone speech, resolve ambiguous segments, correct Whisper text, deduplicate acoustic leakage, or infer identities across meetings. A named candidate remains provisional until individually verified. The second-session expected baseline is 663 anonymous candidates, nine reconciliation-affected candidates, and approximately 654 named candidates, assuming the five supplied identities are accepted and no further inputs change.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_speaker_resolution.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

Do not stage unrelated worktree changes.
