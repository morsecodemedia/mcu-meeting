# MCU Meeting — Temporal acoustic review selection (1.7B.10E.3A)

## Scope

`processing.microphone_review_selection.review_manifest_temporal(report, *, count=20, bins=5)` consumes an existing session evidence report and produces a deterministic metadata-only listening-review manifest. It performs no WAV I/O, acoustic inference, publication, transcript changes, or speaker identification. The existing `review_manifest()` remains unchanged.

## Selection

- Validate unique window IDs, finite half-open time intervals, known acoustic classes, and SHA-256 source hashes.
- Derive five equal-duration temporal bins by default, assigning windows by midpoint. Divide the requested sample count evenly between bins, with remainder assigned to earlier bins.
- Alternate available acoustic classes within each bin, choosing centrally positioned candidates first to avoid selecting only the earliest windows. Redistribute shortfalls among available unselected windows.
- Return chronological unique selections, explicit bin boundaries, per-bin availability/selection counts, limitations, and empty `human_review` fields.
- No random seed is needed; results are independent of input window order. No input mutation.

**Important:** Stratification by acoustic classification is not stratification by human-confirmed source. A `mixed_or_uncertain` result does not establish local speech or silence. Human review is required to label leakage, local-only voice, mixed speech, and non-speech. Temporal coverage improves sampling diversity but does not establish representative classifier performance. Do not tune production thresholds using this selection alone.

## Run against an existing report

```sh
PYTHONPATH="$PWD" .venv/bin/python - <<'PY'
import json
from pathlib import Path
from processing.microphone_review_selection import review_manifest_temporal
source = Path('/tmp/mcu-session-evidence-10E2.json')
out = Path('/tmp/mcu-session-review-temporal-10E3A.json')
if out.exists():
    raise FileExistsError(out)
manifest = review_manifest_temporal(json.loads(source.read_text()), count=20, bins=5)
out.write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
for b in manifest['coverage']['bins']:
    print(b)
print('Selected:', len(manifest['windows']), 'Output:', out)
PY
```

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_microphone_review_selection.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

No generated meeting-specific manifests should be committed to the source repository without an explicit privacy and retention review.
