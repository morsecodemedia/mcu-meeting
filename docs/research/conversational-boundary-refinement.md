# 10F.13.3 — Conversational boundary refinement

This module consumes a `speaker_boundary_refinement` JSON report and emits a **read-only** conversational Markdown projection and JSON boundary proposals. It does not edit recordings, transcription, speaker IDs, human review publications, or other source artifacts.

## Evidence limits

The supplied 10F.13.2 report contains grouped text and source segment IDs, but **not** the original per-segment timestamps or text. Therefore the tool cannot safely create timestamped subturns or map proposed text breaks to particular segment IDs. Explicit internal dialogue markers produce **unverified** soft breaks. `possible_short_exchange` is retained as a review proposal. A duration-only `long_unknown_speaker_passage` flag is not used as proof of multiple speakers.

This is a deliberately limited improvement, not diarization. To create reliable subturns, a subsequent implementation must consume original per-segment timing/text or acoustic speaker-change evidence and preserve the existing human review decisions.

## Install and run

Extract the ZIP into the repository root, without overwriting existing files. Then run:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_conversational_boundary_refinement.py' -v
.venv/bin/python -m processing.conversational_boundary_refinement /tmp/mcu-boundary-10F13-2/transcript-boundary-review.json --output-dir /tmp/mcu-boundary-10F13-3
```

Adjust the input path to where your actual `transcript-boundary-review.json` lives. The output directory must not already exist. Inspect the output before committing.

## Acceptance

- All original source segment IDs conserved, unique, and source-bound.
- Deterministic proposals; no invented speaker IDs or internal timestamps.
- No duration-only splitting; source inputs never rewritten.
- Existing output directories rejected to prevent accidental overwrite.
- Regression suite and `git diff --check` pass before commit.
