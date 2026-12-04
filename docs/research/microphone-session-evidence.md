# MCU Meeting — Session-wide microphone acoustic evidence (1.7B.10E.2)

## Scope

`processing.microphone_session_evidence` reads two **existing** mono PCM16 WAVs in matched nominal-time, nonoverlapping windows and calls `measure_microphone_window` (Option A). It produces a metadata-only JSON report; no speech detection, speaker identification, transcript edits, recording edits, or session-state changes. The implementation processes one window at a time; the report accumulates metadata for at most 10,000 windows.

This is **not** sample-accurate cross-device synchronization. A positive lag is the microphone track arriving later than the application track *within that window*. The script never adjusts the audio based on that lag.

## CLI

From repository root:

```sh
SID=05fda6fe-706c-4e3a-a021-5dccb97bf8f5
DIR="$HOME/.mcu-meeting/sessions/$SID"
.venv/bin/python -m processing.microphone_session_evidence \
  "$DIR/audio/application.wav" "$DIR/audio/microphone.wav" \
  --session-id "$SID" --window-seconds 8 --stride-seconds 8 \
  --output /tmp/mcu-session-evidence.json \
  --review-output /tmp/mcu-session-review.json --review-count 20
```

Output files must **not exist** and must not be in the capture audio directory. Do not run the same output path twice: choose a new path for reruns. The report includes SHA-256 for both source WAVs and verifies them again after processing. Supply `--expected-hashes /path/to/hashes.json` for a JSON object containing `application` and `microphone` digests to enforce a previously registered identity. If either file changes during processing, the run fails without publishing an output. Inputs must be regular files, not symlinks.

The runner rejects mismatched sample rates and unsupported formats; it does not resample. Analysis covers only complete common-duration windows. Any remainder and unequal source frame lengths are recorded as metadata. The window limit prevents accidental unbounded analysis. An eight-second window is the current experimental default; use a larger stride to sample more sparsely. No overlapping windows are allowed.

## Review manifest and experimental results

`--review-output` generates deterministic, classification-stratified **unlabeled** window suggestions with `human_review: null`. The round-robin selection balances *acoustic output categories*, not ground-truth classes. To establish ground truth, reviewers must listen and label local-only speech, leakage, mixed speech, silence/noise, or unclear; do not infer those categories from the acoustic output. Preserve reviewer decisions separately, with audio hashes and exact window timestamps.

Prior experimental ten-window listening review: all ten windows were labeled remote leakage by a human reviewer; five received `remote_leakage_candidate` and five `mixed_or_uncertain`. This positive-only, nonrepresentative dataset cannot establish false-positive rate or production accuracy. The original ten-window manifest was generated outside this module and is not silently substituted for session-wide grid windows.

## Acceptance and limitations

- Option A: unknown or ambiguous peak must produce a null lag and `mixed_or_uncertain`.
- No inference about local voice, noise, speech, or participant identity.
- SHA-256 binds the bytes, not inference/model provenance.
- A candidate is not verified leakage; an uncertain result is not evidence of no leakage.
- No automatic transcript suppression or immutable publication in this milestone.

Run:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_microphone_session_evidence.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
