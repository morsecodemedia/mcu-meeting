# MCU Meeting — Teams GCC-PHAT delay diagnostic (experimental 10F.8)

## Purpose

Compare normalized cross-correlation (NCC) and GCC-PHAT against an already-recorded remote-only Teams interval. This is **not** AEC, speaker identity, or a reliable absolute capture synchronization estimate.

## Installation

Requires NumPy and SciPy in the existing virtual environment. This patch adds no dependencies automatically. Run from the repository root:

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_teams_delay_diagnostic.py' -v
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/python -m processing.teams_delay_diagnostic \
  "$HOME/.mcu-meeting/sessions/4589f693-8578-4f82-bf55-b8d65ed057cf" \
  --start 600 --end 620 --window 2 \
  --output /tmp/mcu-teams-gcc-phat-10F8.json
```

The output path must not exist; the tool refuses to overwrite it. It writes only the requested diagnostic JSON outside the session. Source WAV files are read-only. If rerunning, choose a new output path.

## Interpretation

Positive lag = microphone samples are later than application samples, per `correlate(microphone, application)`. Both estimators search within +/-250 ms. GCC-PHAT uses a zero-padded linear FFT and phase-only weighting. NCC normalizes by the energy of each lag's overlapping region. Both rank **absolute** peaks and report polarity; a negative peak is not assumed to be a valid direct arrival. The runner-up peak excludes +/-10 ms around the strongest peak. GCC-PHAT peak values are normalized relative to the strongest peak and **are not confidence probabilities**.

`agreement_candidate` requires NCC |peak| >= 0.2, NCC margin >= 0.05, GCC margin >= 0.1, and estimator lag agreement <= 2 ms. `stable_lag_candidate` additionally requires >=70% agreement windows (at least three) and a <=2 ms span of accepted GCC lags. These thresholds are exploratory, not validated production cutoffs.

## Limitations

The polyphase FIR resampler supplies anti-alias filtering, but per-window filtering can cause edge effects. Room reflections, nonlinear speaker processing, AEC already present in Teams, polarity, and clock drift can cause multiple peaks or unstable delay. A stable estimate does not prove an acoustic path, and an unstable estimate does not disprove leakage. This implementation does not identify double-talk or suppress remote speech. The local filesystem must be trusted; the CLI is not designed for attacker-controlled concurrent filesystem mutations.

## Tests and review gates

Nine deterministic synthetic tests cover signed delay, polarity inversion, reflection, additive noise, silence, periodic ambiguity, input validation, and polyphase resampling. Full repository regression and real Teams recording execution must be performed on the workstation. Do not commit until both pass and the output is reviewed. Original session and prior publications must remain unchanged.
