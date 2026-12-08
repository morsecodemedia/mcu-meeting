# MCU Meeting — 1.7B.10F.7C.2B: Textual review TUI

This is a **presentation adapter**, not a reconciliation engine. It uses the
existing headless review service for every candidate decision and export. The
verified local-session loader authenticates the assembly before exposing text.
The optional semantic publication is checked for internal publication integrity
before Priority 1 candidate selection. Interval observations never imply a
candidate-level decision.

## Requirements

Install Textual into the project virtual environment:

```sh
.venv/bin/python -m pip install textual
```

`mpv` is optional for audio playback (`brew install mpv`). The player receives
bounded PCM16 from the existing local adapter, wrapped into an in-memory WAV,
via stdin. No audio clips are written. No network services are started.

## Launch for the original test session

```sh
.venv/bin/python -m processing.utterance_review_tui \
  05fda6fe-706c-4e3a-a021-5dccb97bf8f5 \
  bd59f6bef87eaa4c24417b8c700290ad7ac3f714f06b744a8cb023b86f729136 \
  --semantic-fingerprint 278520730ce5ec3634d3cf989208fff08a7ee9f6e7f1983285fca17ca9826b16 \
  --observations /tmp/mcu-semantic-priority1-listening-10F6.json \
  --export /tmp/mcu-utterance-review-tui-draft-10F7C2B.json
```

If no semantic fingerprint is provided, the review covers all manifest candidates.
The `--export` file must **not** already exist; exports are created exclusively
with mode 0600. A second export to the same path is rejected rather than
silently overwriting a prior review. Use a new output path for each export.

## Controls

- `n`/`p`: next/previous candidate (stable candidate-ID order).
- `a`/`m`: play bounded application/microphone excerpt around overlap.
- `x`: stop playback.
- `s`: explicit same spoken event; `d`: explicit distinct events.
- `u`: clear candidate decision (unresolved).
- `e`: export deterministic validated JSON draft; `q`: quit.

Review decisions are in-memory until exported. Quitting without exporting
loses the draft. Exported JSON is not an immutable decision publication and
is not automatically imported or applied. No original transcript, WAV, or
reconciliation publication is modified. Textual and mpv are only presentation
and playback dependencies; neither validates candidate identity.

## Validation

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_utterance_review_tui.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

## Known limitations

The TUI plays each track separately; it does not perform sample-accurate
cross-track alignment. The semantic publication is verified for internal
integrity, while the loader independently verifies assembly provenance; the
TUI does not independently rebind semantic publication bytes to all upstream
source hashes. The trusted local filesystem assumption of the 2A audio adapter
still applies. Playback errors are surfaced in the TUI. Keyboard actions do not
make a transcript duplicate verdict.
