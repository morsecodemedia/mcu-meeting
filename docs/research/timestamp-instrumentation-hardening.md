# MCU Meeting — timestamp sidecar hardening (10F.9)

`inspect_sidecar(path, expected_source, wav_path=...)` classifies optional timing evidence as `unavailable`, `invalid`, `inconsistent`, or `observed_not_aligned`. A frame-count mismatch is `inconsistent`, **not** a capture failure. Clock domains remain distinct and are not synchronized. No original WAV is changed.

The coordinator should pass the corresponding verified WAV path to the inspector. Existing `--sample-timing` remains opt-in. Test both legacy and timing-aware recording; do not change the WAV writer.

## Gates

```sh
swift build -c release --package-path capture/macos
swiftc capture/macos/AudioCore/CaptureTimingAccumulator.swift capture/macos/Tests/CaptureTimingAccumulatorSmoke.swift -o /tmp/mcu-timing-smoke
/tmp/mcu-timing-smoke
.venv/bin/python -m unittest discover -s tests -p 'test_sample_timing_hardening.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

The standalone Swift smoke test compiles the shared accumulator directly, without invoking either capture device. Source timestamps are diagnostics, not acoustic proof.
