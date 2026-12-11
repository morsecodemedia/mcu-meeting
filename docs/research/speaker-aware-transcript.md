# 10F.14 — Speaker-aware transcript projection

Read-only, evidence-bound projection. Uses `processing.speaker_attribution_discovery.verify_attribution` and verifies the **original assembly transcript SHA** from attribution identity. The evidence-preserving transcript export is independently checked against original assembly segments. Source evidence is never changed.

Candidate speaker labels are **provisional** (even when publication verification passes). Ambiguous/unresolved rows display `SPEAKER_UNKNOWN`. Each segment appears exactly once across the primary/companion lanes; no cross-track deduplication. The JSON retains every segment's candidate/human-review evidence and source text. Turns group only same source, speaker, attribution status, short gaps, and bounded durations.

## Run

Use an **existing empty** output directory (the exporter creates only the output files):

```bash
SID=05fda6fe-706c-4e3a-a021-5dccb97bf8f5
ASM=bd59f6bef87eaa4c24417b8c700290ad7ac3f714f06b744a8cb023b86f729136
ATTR=fc9674c3fc496c666a10888a41798f654c893eb1ababea952f78b63608a0de32
mkdir -p /tmp/mcu-speaker-aware-10F14
.venv/bin/python -m processing.speaker_aware_transcript \
  /tmp/mcu-transcript-10F12/transcript.json \
  --attribution-dir "$HOME/.mcu-meeting/sessions/$SID/processing/speaker_attribution/$ATTR" \
  --assembly-transcript "$HOME/.mcu-meeting/sessions/$SID/processing/assembly/$ASM/transcript.json" \
  --output-dir /tmp/mcu-speaker-aware-10F14
```

Outputs: `transcript-speaker-aware.md` and `transcript-speaker-aware.json`. Refuses to overwrite. If rerunning, choose a fresh output directory.

## Acceptance

Expected for the November session: 887 segments; 286 `candidate`, 199 `ambiguous`, 402 `unresolved`. Existing speaker labels must remain provisional; no inferred participant names. Validate 849 existing regression tests plus 9 new tests. Verify actual output and readability before commit.

## Evidence limitation

Publication integrity verification is not full verification of all original diarization/audio source files. This exporter checks the assembly transcript hash and the publication's identity/payload integrity. Its `evidence_level` (including `legacy_experimental` if present) is preserved and not upgraded. Timing and speaker candidates remain subject to source inference limitations.
