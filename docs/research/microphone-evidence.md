# MCU Meeting — Microphone Acoustic Evidence (1.7B.10C.2)

## Scope

Pure deterministic evaluation of **precomputed** cross-track acoustic measurements. This module does not read WAV files, run VAD, transcribe speech, identify speakers, or modify artifacts. Classification is only `remote_leakage_candidate` or `mixed_or_uncertain`. A candidate is **not** a verified leakage finding.

## API

`evaluate_microphone_evidence(measurements, thresholds=None)` accepts a mapping with required fields `similarity`, `lag_seconds` (nullable), `application_rms`, `microphone_rms`, `peak_status` (`estimated` or `unknown`); optional `peak_reason` and `source_ref`. All numeric values must be finite; similarity is within `[0,1]`, RMS values nonnegative. No extra fields accepted. The `EvidenceThresholds` frozen dataclass holds configurable defaults.

Returns JSON-serializable `schema_version`, `classification`, ordered `reasons`, normalized `measurements`, and `thresholds`. The input is not mutated.

## Experimental thresholds

- Correlation similarity at least `0.30`.
- Application and microphone RMS each at least `0.001` (normalized float PCM).
- Absolute lag at most `0.25` seconds, with an actual lag measurement required.

These thresholds are exploratory, calibrated against **only ten** manually reviewed windows from one session; they are not validated for production accuracy. A peak marked `unknown` is preserved as `ambiguous_peak_quality` but does not independently block a leakage candidate if the other measurements pass. An absent lag or low signal energy does block a candidate. No speech/noise or local-voice classification is inferred from weak correlation.

## Integration boundaries

Audio extraction and alignment remain separate. Callers must ensure both windows refer to the same time interval and sampling conditions. Use `processing.alignment` to obtain similarity/lag where appropriate, but inspect its return status and do not invent a lag when unavailable. Model provenance, input hashes, publication, and review workflow are **not** implemented in this milestone. Never suppress transcript content based solely on this evaluator.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_microphone_evidence.py' -v
.venv/bin/python -m unittest discover -s tests -q
```
