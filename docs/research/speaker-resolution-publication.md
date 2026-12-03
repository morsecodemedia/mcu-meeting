# Named speaker resolution publication — 1.7B.10D.4

This stage publishes a **provisional** named transcript view. It does not alter capture, assembly, attribution, or session manifest state.

## Inputs

`process_speaker_resolution(session_dir, session_id, assembly_fingerprint, attribution_fingerprint, identity_map)`

- Published assembly `processing/assembly/<assembly-fingerprint>/transcript.json`.
- **Verified** immutable attribution publication `processing/speaker_attribution/<attribution-fingerprint>/attribution.json` and its provenance.
- Human-listening identity map (schema v1) with explicit session, source, and cluster-to-name/role assignments.
- Reconciliation findings already contained in the hashed transcript assembly.

The coordinator verifies upstream publication integrity and confirms its recorded transcript hash and assembly fingerprint match the current inputs. It does **not** upgrade historical `legacy_experimental` diarization provenance. It does not revalidate the original model run from raw audio.

## Output

`processing/speaker_resolution/<resolution-fingerprint>/`

- `resolved_transcript.json` — canonical JSON with original segments, attribution evidence, provisional names, and review flags.
- `provenance.json` — identity and content SHA-256.

Identity includes version, session UUID, assembly fingerprint, transcript hash (which includes reconciliation findings), upstream attribution fingerprint and file hash, exact identity map, and inherited evidence level. Identical inputs yield the same fingerprint.

Publication is atomic and no-replace on macOS. Reuse verifies the existing publication; corruption blocks execution. Discovery is read-only and reports staging, unexpected entries, and corruption. Existing staging is preserved for manual inspection.

## Status semantics

`named_candidate` is **not** a verified speaker statement. `needs_review`, `ambiguous`, and `unresolved` remain unnamed. Microphone segments remain unresolved until independent source validation. The output is not a corrected or deduplicated transcript.

## Tests and acceptance

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_speaker_resolution_*' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

For the second session, compare against 1,754 records: 654 named candidates, 9 needs review, 181 ambiguous, 910 unresolved. Do not force counts when inputs differ. Do not stage unrelated worktree changes.
