# MCU Meeting — Verified semantic-review coordinator (1.7B.10F.5)

## Contract

`process_semantic_review(sessions_root, session_id, assembly_fingerprint)` requires an explicit fingerprint. It does not select the latest assembly. It calls `discover_assemblies` and requires the exact requested assembly to be `verified_complete` with `verification_level=source_verified`, including the contributing transcription checkpoints. It reads the transcript from that verified assembly, then rechecks assembly discovery before publication.

It deterministically builds the existing candidate manifest and semantic review, binds their canonical SHA-256 hashes and the raw transcript SHA-256 to the existing semantic-review identity, and publishes with the existing exclusive no-replace publisher. Existing matching publications are reused only after full `source_verified` verification; corrupt or mismatched publications fail closed. A competing publisher's `FileExistsError` is handled by verifying the winner, never by overwriting it.

The candidate manifest is a deterministic *derived* artifact and is temporarily serialized outside the session for source verification. The original transcript, assembly, human decisions, and candidate classifications are never modified. The only intended persistent write is the immutable semantic-review publication.

## Limitations and operational boundaries

- `source_verified` establishes consistency with the supplied verified assembly and its contributing checkpoint artifacts, not independent authenticity of the original recording.
- Assembly discovery is checked twice, but this is not an atomic snapshot of all upstream files. Concurrent mutation of upstream evidence is outside the coordinator's guarantees; the session's upstream lifecycle must enforce immutability. The coordinator does not acquire the assembly processing lock.
- The publication layer's existing validation, staging, and symlink protections apply. No duplicate verdict, speaker identification, transcript suppression, or automatic reconciliation occurs.
- The coordinator has no CLI in this milestone. No real-session publication should occur until focused/full tests and a temporary-session validation pass.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_semantic_review_coordinator.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
