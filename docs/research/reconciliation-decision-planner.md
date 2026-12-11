# MCU Meeting — 1.7B.10F.10 Read-only reconciliation decision planner

`plan_verified_reconciliation(sessions_root, session_id, assembly_fingerprint, publication_fingerprint)` verifies the assembly through `load_verified_review_session`, source-verifies the immutable human-review publication, and recomputes the candidate manifest and semantic review. It returns a deterministic JSON-compatible plan, without writes.

`build_reconciliation_plan(manifest, segments, semantic_review, human_review, *, publication_fingerprint, publication_identity)` is a pure, consistency-checked planner for **already independently verified** source objects. It does not authenticate the source transcript; prefer the verified wrapper for real sessions.

Every candidate in the manifest appears in the plan, not just the selected nine. `same_spoken_event` means `duplicate_resolution_consideration`, **not** authorization to delete or merge. `distinct_spoken_events` means `preserve_both`; absent explicit review means `requires_review`. Semantic classifications are retained for diagnostic context only and never create human decisions.

A shared-segment graph is built across the entire candidate manifest. If any candidate shares an application or microphone segment with another candidate, independent resolution is blocked and related candidate IDs are included. No actual reconciliation action is executed.

## Real-session smoke test

```sh
.venv/bin/python - <<'PY'
import json
from pathlib import Path
from processing.reconciliation_decision_planner import plan_verified_reconciliation
root = Path.home() / '.mcu-meeting/sessions'
plan = plan_verified_reconciliation(
    root,
    '05fda6fe-706c-4e3a-a021-5dccb97bf8f5',
    'bd59f6bef87eaa4c24417b8c700290ad7ac3f714f06b744a8cb023b86f729136',
    '1fb330c0d8267cf1a01fd6a65939ce9994d571d7e4a349a28f103b584970368c',
)
print(json.dumps({k: v for k,v in plan.items() if k != 'records'}, indent=2))
assert plan['candidate_count'] == 797
assert plan['decision_count'] == 7
assert plan['selected_count'] == 9
print('PASS: read-only source-verified reconciliation plan')
PY
```

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_decision_planner.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

## Limitations

- Source verification is subject to the existing trusted-local-filesystem and immutable-publication assumptions. This does not protect against concurrent hostile filesystem mutation.
- No acoustic identity proof, automatic duplicate verdict, transcript rewriting, merge, deletion, or publication.
- Candidate-level human decisions are reviewer judgments, not definitive acoustic truth.
- Shared-segment detection is conservative: it blocks independent resolution even when another edge is unreviewed.
