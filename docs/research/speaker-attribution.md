# MCU Meeting — Deterministic Speaker Attribution (1.7B.10B.3)

## Status

Initial pure-function implementation. **Candidate** means eligible for review, not confirmed speaker identity. No file publication, processing coordinator integration, speaker naming, or transcript rewriting is implemented here.

## Inputs

`attribute_segments(transcript, diarization, reviewed_clusters, mixed_clusters, thresholds=None)` takes:

- `transcript`: `{"segments": [...]}` with unique nonempty `id`, nonempty `source`, and `start_seconds`/`end_seconds`.
- `diarization`: `{"speaker_turns": [...]}` with nonempty `speaker`, nonempty `source`, and valid seconds-based timestamps. Every turn must explicitly carry its source; adapt source-scoped experimental pyannote output before invoking this function.
- `reviewed_clusters`: human-supported anonymous speaker IDs.
- `mixed_clusters`: clusters judged inconsistent; these cannot win an assignment.
- `AttributionThresholds`: default minimum dominant coverage `0.60`, minimum dominance `0.75`, and maximum mixed-cluster overlap `0.0` seconds.

Inputs are not modified. Invalid diarization turns, duplicate segment IDs, invalid cluster sets, and invalid configuration raise `ValueError`. Transcript segments with invalid intervals receive `invalid` status. Nonfinite input timestamps are rejected or classified as invalid, as appropriate.

## Interval semantics

Intervals are half-open `[start, end)`. Diarization turns are clipped to each transcript segment. Per-speaker evidence uses the **union** of that speaker's clipped intervals, preventing double counting within a cluster. Dominance is `winner_seconds / sum(reviewed_speaker_seconds)`; the denominator can count overlapping time for different speakers because it measures competing speaker evidence, **not elapsed time**. Coverage is `winner_seconds / segment_duration`. Competing evidence is the sum of other reviewed-speaker durations. Simultaneous speech is the wall-clock union of intervals where at least two distinct speakers are active. Mixed overlap is the wall-clock union of all mixed-cluster intervals, so mixed clusters are not double-counted.

Ties are resolved lexicographically by speaker ID for reproducibility, but remain ambiguous under the default dominance threshold. Reasons are emitted in fixed order: `insufficient_coverage`, `competing_speaker_evidence`, `mixed_cluster_overlap`.

## Output contract (schema version 1)

Returned dictionary includes `schema_version`, `thresholds`, sorted `reviewed_clusters`, sorted `mixed_clusters`, and ordered `attributions` (one per transcript segment). Each attribution has `segment_id`, `source`, original timestamps, `speaker` (only set for candidates), `status`, `reasons`, `coverage`, `dominance`, `speaker_evidence_seconds`, `competing_speaker_seconds`, `mixed_overlap_seconds`, `simultaneous_speech_seconds`, and `turn_indices` (indices into the supplied diarization turn array).

Statuses: `candidate` (thresholds passed), `ambiguous` (reviewed evidence exists but thresholds fail), `unresolved` (no matching-source turns or no reviewed evidence), `invalid` (bad transcript interval). No real-world identities are inferred.

The output is a derived assessment, not a cryptographically bound or published artifact. Source hashes, provenance, immutable publication, and processing-state integration are separate future milestones.

## Known limitations

- Diarization is probabilistic upstream; these rules are deterministic heuristics, **not calibrated confidence**.
- A Whisper segment can contain multiple speakers. This version returns one candidate or no assignment, not word-level attribution.
- Microphone segments remain unresolved without same-source diarization. Acoustic bleed and cross-source identity linking require separate evaluation.
- Timebase synchronization is assumed within each source. Launch timestamps do not establish sample-accurate cross-track alignment.
- Reviewed cluster status reflects a human check of representative clips, not verification of every turn.
- The engine scans turns per segment; indexing for large sessions can be added without changing semantics.
- Output floats are unrounded; stable serialization requires an explicitly chosen canonical JSON policy in the future publication stage.

## Tests

Run from repository root after placing the files:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_speaker_attribution.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

Do not stage unrelated local changes. The existing transcript assembly and diarization output remain immutable.

## Milestone 1.7B.10B.5 — Immutable publication

Additional modules: `speaker_attribution_identity`, `speaker_attribution_publisher`,
`speaker_attribution_discovery`, and `speaker_attribution_coordinator`.

Identity is SHA-256 of canonical JSON containing the assembly fingerprint,
exact transcript/diarization/audio SHA-256 digests, reviewed/mixed speaker sets,
thresholds, algorithm version, and evidence level. Historical experimental
pyannote results are explicitly `legacy_experimental`; they **must not** be
represented as verified inference provenance. Verified inference requires
model ID, revision, and inference configuration (the caller is responsible for
establishing their authenticity).

The coordinator requires explicit paths to source artifacts and does not update
session manifests or alter input files. Legacy source-scoped diarization turns
are normalized in memory. It publishes to:

`processing/speaker_attribution/<fingerprint>/{attribution.json,provenance.json}`

Publication uses macOS exclusive directory rename, fsync, and canonical JSON;
existing directories are never replaced. A repeat invocation verifies and
reuses the publication. Discovery is read-only, preserves interrupted staging
entries, and classifies malformed entries for investigation. `verify_attribution`
checks publication identity, checksum, canonical serialization, and structural
fields. Pass `expected_source_hashes` to additionally rehash original source
files; without it, verification is **publication-only**, not source-verified.

Limitations: no full provenance verification for the historical experimental
model run; no audio-to-diarization semantic proof; no speaker naming, microphone
inference, manifest transitions, or cross-track merging. Candidate assignments
are not human-verified identities. The coordinator should only be invoked with
an explicitly selected, verified assembly; assembly verification remains a
separate upstream responsibility.

Tests: `python -m unittest discover -s tests -p 'test_speaker_attribution_*.py' -v`.
The publisher's macOS-specific integration tests are skipped on other systems.
