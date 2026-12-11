# 10F.13.2 — Speaker boundary refinement

This is a **read-only uncertainty annotation** on the 10F.13.1 grouped JSON. It does not split text, invent speaker identities, infer audio-based speaker changes, or modify source artifacts. It flags possible internal dialogue markers, short exchanges, and long unknown-speaker passages. Flags are not proof of multiple speakers.

Run:

```bash
.venv/bin/python -m processing.speaker_boundary_refinement /tmp/mcu-grouped-10F13-1/transcript-grouped.json --output-dir /tmp/mcu-boundary-10F13-2
```

Outputs: `transcript-boundary-review.json` and `.md`. Existing outputs cannot be overwritten. Both lanes and every segment reference remain. Speaker labels from source are retained but not promoted to verified identities. Genuine speaker-turn splitting requires token-level time alignment and verified diarization evidence; this patch does not claim to provide it.
