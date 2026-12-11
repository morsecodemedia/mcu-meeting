# 10F.15A.3 — Acoustic echo explainability (experimental)

Read-only evidence diagnostic. It does **not** infer speaker identity or confirm local speech.

For each 2-second window, mean-center audio, select NCC delay candidates from the first half only, fit a regularized 48-tap FIR acoustic transfer function on the training half, and report out-of-sample explained microphone energy on the held-out half. Delay search is bounded to ±80 ms. A held-out R² >= 0.70 is labeled `likely_remote_leakage`, but **local speech may still overlap**. Other cases remain `uncertain`. No audio is subtracted, rewritten, or published.

Important limitations: fixed-delay linear FIR cannot represent all reverberation, AEC, nonlinear distortion, clock drift, or time-varying echo. Speech activity is not calibrated; unexplained residual is not proof of local speech. The train/test halves are adjacent and may share temporal structure. Positive lag means microphone delayed relative to application in the file timeline. These results are not synchronized physical delay estimates.

## Install and validate

```sh
cd ~/Sites/personal/mcu-meeting
unzip -n ~/Downloads/mcu-acoustic-echo-explainability-10F15A3.zip -d .
.venv/bin/python -m unittest discover -s tests -p 'test_acoustic_echo_explainability.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
git status -sb
```

## Real session

```sh
SID=05fda6fe-706c-4e3a-a021-5dccb97bf8f5
.venv/bin/python -m processing.acoustic_echo_explainability \
  "$HOME/.mcu-meeting/sessions/$SID" \
  --start 600 --end 620 --window 2 \
  --output /tmp/mcu-acoustic-echo-10F15A3.json
```

The output file must not exist. Preserve source WAVs and do not commit until real-session regression and report review. No automatic speaker attribution or source classification beyond evidence of leakage.
