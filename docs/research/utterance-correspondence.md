# MCU Meeting — Bounded utterance correspondence evidence (1.7B.10F.7A)

## Status

Experimental, pure Python, read-only. Does not publish, transcribe, identify speakers, modify artifacts, or decide duplicates.

## API

`evaluate_utterance_correspondence(candidate, application_segment, microphone_segment, *, assembly_fingerprint, application_attribution=None, microphone_attribution=None, human_review=None)`

The candidate must have a valid assembly-scoped candidate ID, matching source segment IDs, and matching half-open temporal overlap in integer microseconds. Both segments require valid finite intervals and text. Attribution records, if supplied, must match segment ID, source and exact timestamps; statuses are `candidate`, `ambiguous`, `unresolved`, `invalid`. Speaker identifiers are **source-scoped** and are never compared across tracks to establish identity. Coverage/dominance and mixed/simultaneous overlap are retained as diagnostics only.

Without explicitly bound human correspondence review, output is always `insufficient_correspondence_evidence`, even for identical text, matching anonymous speaker IDs or simultaneous speech. An optional review requires exact candidate ID, both segment IDs, overlap bounds, `method: human_listening` and one of:

- `same_spoken_event` -> `same_utterance_candidate`
- `distinct_spoken_events` -> `different_utterance_evidence`

Human review represents a provisional judgement, **not** cryptographic or acoustic proof. Do not convert the prior interval-level `different_speakers_or_overlapping_speech` observations into candidate-level `distinct_spoken_events` without an explicit review decision for each pair.

## Limitations and follow-up

No independent acoustic correspondence inference, source synchronization, or cross-meeting identity. No deduplication, suppression, or change to reconciliation priority. For durable use, bind human review to independently verified source publication hashes and review provenance. Current candidate IDs do not bind transcript text. Validate upstream assembly/manifest before calling; this evaluator only checks the supplied pair and source interval consistency.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_utterance_correspondence.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
