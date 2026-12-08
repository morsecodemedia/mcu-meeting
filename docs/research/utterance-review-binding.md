# MCU Meeting — Candidate-level utterance review binding (1.7B.10F.7B)

`build_utterance_review_bindings(manifest, segments, *, observations=None, decisions=None)` produces a deterministic, read-only JSON-compatible review view.

The supplied manifest must exactly match `build_review_manifest(assembly_fingerprint, segments)`. This is a consistency check, not independent authentication of the upstream assembly; verify that separately before invoking this function.

- `observations`: optional list of `{"interval_seconds": [start, end], "finding": "..."}`. Intervals must be finite, nonnegative and increasing. An observation is associated with candidates by temporal overlap for display only. It **never** creates a candidate-level decision.
- `decisions`: optional list of explicit seven-field `human_review` records: `candidate_id`, `application_segment_id`, `microphone_segment_id`, `overlap_start_us`, `overlap_end_us`, `method` (`human_listening`), and `decision` (`same_spoken_event` or `distinct_spoken_events`). All five identity/overlap fields must match the manifest exactly. Duplicate or conflicting decisions are rejected.
- Each candidate is evaluated by existing `evaluate_utterance_correspondence`; unreviewed candidates remain `insufficient_correspondence_evidence`.

Output includes sorted candidate records, original candidate classifications, ready-to-fill `review_request` identity fields, indices of overlapping interval observations, correspondence diagnostics, counts, and preserved observations. No original evidence is modified or published. Reviewer decisions are not verified acoustic identity or automatic duplicate verdicts. Speaker IDs are source-scoped.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_utterance_review_binding.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
