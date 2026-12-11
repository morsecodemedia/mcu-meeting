# MCU Meeting 10F.13 — Readable transcript projection

This is a **two-lane reading aid**, not a deduplicated transcript. The primary lane includes all application segments and microphone segments with no strictly positive temporal overlap against any application segment. All other microphone segments remain verbatim in the companion lane. Both lanes together include every source segment exactly once. Timing overlap alone never proves identical speech; no text is edited, speaker identity inferred, or candidate automatically resolved.

## Usage

```sh
mkdir -p /tmp/mcu-readable-10F13
.venv/bin/python -m processing.readable_transcript \
  /tmp/mcu-transcript-10F12/transcript.json \
  --output-dir /tmp/mcu-readable-10F13
```

Outputs are `transcript-readable.md` and `transcript-readable-manifest.json`, created exclusively (never overwritten). The manifest binds to the exact source JSON bytes by SHA-256, records source provenance and the complete segment ID partition. Output directory must already exist and be outside the source directory. The exporter does not modify session evidence or write to a session folder.

## Limitations and next steps

- Primary lane is **not** guaranteed speech-complete; review companion lane for microphone-only speech occurring simultaneously with application segments.
- The algorithm uses time overlap only to arrange reading lanes, not to infer duplicates, same speakers, or correspondence.
- The projection requires the previously exported JSON; it does not independently reverify assembly provenance. The source JSON SHA binds the derived output to the input bytes.
- It does not implement acoustic alignment, echo cancellation, lexical matching, diarization, or transcript rewriting.
- Outputs should not be used for automated meeting intelligence without considering both lanes and uncertainty.

## Validation

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_readable_transcript.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
