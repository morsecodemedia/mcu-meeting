# MCU Meeting — Bounded microphone measurements (1.7B.10E.1)

## Scope

`processing.microphone_measurements.measure_microphone_window(application_samples, microphone_samples, sample_rate, *, max_lag_seconds=0.25, source_ref=None)` takes **already extracted, time-matched mono sample windows** and returns a JSON-serializable dictionary with `schema_version`, `measurements`, `evaluation`, and `diagnostics`.

No WAV I/O, VAD, speaker identity inference, transcript suppression, session state changes, or publication is performed. Caller is responsible for ensuring sample alignment and matching time intervals. Window sample counts must match. Inputs must be finite numeric 1D arrays with at least two samples, a finite positive sample rate no greater than 192 kHz, and duration no greater than 12 seconds.

## Option A — Conservative lag policy

Call existing `alignment.estimate_offset` and `alignment.peak_quality` with the same lag bound (up to 250 ms). A usable lag requires **both** results to have `status=estimated` and to agree within one sample. If either is `unknown` (including `ambiguous_peak`) or estimates disagree, set `lag_seconds=null`, `peak_status=unknown`, preserve the reason, and require the downstream evaluator's `mixed_or_uncertain` result. Do not invent a zero lag. A correlation similarity value may remain measurable without a usable lag; this is evidence, not proof of leakage.

RMS is measured from uncentered original samples. `measurements` conforms to `evaluate_microphone_evidence` input schema. `evaluation` is the existing evaluator output. `diagnostics` records statuses and reasons, not raw audio or full correlation arrays. The evaluator's experimental similarity/energy thresholds remain unchanged.

## Limitations

A `remote_leakage_candidate` is not verified leakage; `mixed_or_uncertain` does not establish local speech or non-speech. Strong correlation with ambiguous peaks will intentionally be uncertain, even for some known leakage clips. The adapter does not infer whether audio windows contain speech, and does not calculate the global offset between capture devices. The 12-second limit is a bounded-memory guard, not a calibration result. Production thresholds and actual session-wide extraction require separate validation.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_microphone_measurements.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
