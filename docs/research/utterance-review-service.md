# MCU Meeting — Headless utterance review application service (1.7B.10F.7C.1)

## Purpose

UI-independent, in-process Python API suitable for a future TUI, local browser adapter, or native application. No HTTP server, daemon, audio I/O, filesystem writes, or implicit review decisions. The caller must independently verify the assembly publication and provenance before providing transcript segments and a candidate manifest.

## API

- `prepare_review_session(manifest, segments, *, observations=None, candidate_ids=None)` validates the exact recomputed manifest and returns a JSON-compatible draft snapshot. `candidate_ids` optionally scopes navigation; otherwise all candidates are selected.
- `list_review_candidates(state, manifest, segments, *, offset=0, limit=25)` pages candidate evidence in stable candidate-ID order (limit 1–100).
- `get_review_candidate(state, manifest, segments, candidate_id)` returns one selected candidate, paired source segments, and overlapping observations. Source transcript text remains local to the caller.
- `set_review_decision(state, manifest, segments, candidate_id, decision)` returns a **new** validated draft; `decision` is `same_spoken_event`, `distinct_spoken_events`, or `None` (clear). Only an explicit user action should call this function with a non-null decision. Never treat a listening observation as a decision.
- `export_review_draft(state, manifest, segments)` returns a deterministic JSON-compatible view with exact seven-field human-review bindings, source-scoped correspondence classifications, selected candidate records, and preserved observations. Export is data only: the caller decides where to save it and must apply normal file permission and integrity controls.

Every operation revalidates the manifest against supplied segments and validates draft decisions through `build_utterance_review_bindings` / `evaluate_utterance_correspondence`. All source objects remain unchanged. This is **not** a durable decision publication or cryptographic source authentication layer.

## Future adapters

A Textual or Bubble Tea TUI may call this in-process or through a versioned local adapter. Browser and SwiftUI frontends should consume the same application semantics without duplicating evidence validation. Do not expose transcript or audio over a network interface by default.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_utterance_review_service.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
