# 10F.15A.1 — Read-only acoustic source evidence

Exploratory window-level diagnostics for mono PCM16 application and microphone WAVs. No source file is modified. JSON report must be written outside the session using exclusive creation.

## Install

Unzip at the repository root. Dependencies: NumPy, SciPy (already used by `teams_delay_diagnostic.py`).

## Run

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_acoustic_source_evidence.py' -v
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python -m processing.acoustic_source_evidence \
  "$HOME/.mcu-meeting/sessions/05fda6fe-706c-4e3a-a021-5dccb97bf8f5" \
  --start 600 --end 620 --window 2 \
  --output /tmp/mcu-acoustic-evidence-10F15A1.json
```

Use a fresh output filename for reruns. Run `git diff --check` and inspect `git status -sb` before committing.

## Classification and constraints

`likely_remote_leakage` requires strong absolute normalized cross-correlation and separated peak; **does not rule out local speech**. All other windows are `uncertain` because correlation and band-energy proxies alone cannot verify local speech or mixed overlap. The `mic_speech_proxy` field is an uncalibrated band-energy diagnostic, not VAD. `likely_local_speech` and `mixed` are reserved for future validated detectors and are intentionally never emitted in this version.

Lag search is limited to ±80 ms and can fail if track origins differ by more than this, if the delay drifts, or under acoustic reflections, AEC, clipping, and other transformations. No reliable global lag was established in prior Teams experiments. The existing GCC-PHAT module is left unchanged; this module uses bounded overlap-normalized NCC for an independent conservative measurement. Source hashes are SHA-256. The report is not a synchronization proof, diarization, speaker identity, echo cancellation, or a replacement for manual listening.

## Acceptance

Confirm tests, 10 complete windows, unchanged WAV hashes, finite metrics, and conservative uncertainty. Do not promote window classifications to speaker assignments. Follow up with synchronized timing evidence, calibrated VAD, and leakage-aware residual validation before microphone diarization.
