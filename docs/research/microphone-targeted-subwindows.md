# MCU Meeting — 1.7B.10E.3C targeted subwindow experiment

Experimental, read-only acoustic analysis of **ten already human-reviewed eight-second parent intervals** from session `05fda6fe-706c-4e3a-a021-5dccb97bf8f5`. Each parent yields four nonoverlapping two-second windows (40 total). Existing Option A lag policy and thresholds remain unchanged.

## Inputs and provenance

The CLI reads the temporal review manifest created by `review_manifest_temporal`, plus original application/microphone mono PCM16 WAVs. The ten parent IDs are explicitly fixed in `TARGETS` based on listening notes: `000028`, `000029` (local speech plus remote leakage), and `000117`, `000118`, `000128`, `000129`, `000172`, `000174`, `000179`, `000180` (remote speech leakage plus keyboard noise). The two parent categories are *context*, not child ground truth. Parent timestamps must span eight seconds and align to four exact two-second frame windows.

The runner verifies both full WAV SHA-256 hashes against the manifest, rejects invalid or mismatched audio, reads only selected frames, and rechecks hashes after analysis. Nominal common timestamps are not sample-accurate device synchronization. No speech-source identification, audio extraction, transcript modification, session mutation, or suppression occurs.

## Run

```sh
SID=05fda6fe-706c-4e3a-a021-5dccb97bf8f5
DIR="$HOME/.mcu-meeting/sessions/$SID"
.venv/bin/python -m processing.microphone_targeted_subwindows \
  "$DIR/audio/application.wav" "$DIR/audio/microphone.wav" \
  --manifest /tmp/mcu-session-review-temporal-10E3A.json \
  --output /tmp/mcu-targeted-evidence-10E3C.json \
  --review-output /tmp/mcu-targeted-review-10E3C.json \
  --review-count 10
```

Outputs are new-only and must be outside the capture audio directory. Review selection prioritizes one uncertain child per parent (where available), then additional uncertain children, without assigning human labels. Review the paired WAV excerpts manually and independently; do not infer two-second labels from the eight-second parents. The runner does not create listening clips.

## Acceptance

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_microphone_targeted_subwindows.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

No changes to existing modules or calibration thresholds. This experiment cannot establish precision or false-positive rates without independently reviewed local-only and non-speech negative controls.
