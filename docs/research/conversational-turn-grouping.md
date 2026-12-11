# MCU Meeting 10F.13.1 — Conversational Turn Grouping

Read-only presentation projection built on 10F.13. Requires `processing.readable_transcript` and the original `transcript.json` plus its matching `transcript-readable-manifest.json`.

## Command

```bash
mkdir -p /tmp/mcu-grouped-10F13-1
.venv/bin/python -m processing.conversational_turn_grouping \
  /tmp/mcu-transcript-10F12/transcript.json \
  --projection-manifest /tmp/mcu-readable-10F13/transcript-readable-manifest.json \
  --output-dir /tmp/mcu-grouped-10F13-1
```

Creates `transcript-grouped.md` and `transcript-grouped.json` exclusively (no overwrite).

## Policy

Groups only within the same reading lane and audio source, with <=1.5 seconds between segments and <=30 seconds per turn. Breaks at explicit distinct-event annotations and leading dialogue dashes. Stable `SPEAKER_XX` labels are reused only when present in source; all unresolved or arbitrary labels become `SPEAKER_UNKNOWN`. Does not infer speakers, deduplicate, edit transcription text, or merge across lanes. All source segment IDs and human decisions remain in JSON and Markdown.

## Limitations

Unknown speakers can change within a grouped turn. Grouping is not proof of speaker continuity. The primary lane alone is not complete; consult companion lane. Source speaker labels are assumed upstream supplied, not independently verified by this presentation layer. Source hash is checked against the projection manifest. Review the result before downstream use.
