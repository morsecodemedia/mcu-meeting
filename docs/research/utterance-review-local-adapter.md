# MCU Meeting — Verified local review and audio adapter (1.7B.10F.7C.2A)

## Scope

`load_verified_review_session(sessions_root, session_id, assembly_fingerprint, *, observations=None, candidate_ids=None)` requires `discover_assemblies()` to report `verified_complete` and `source_verified`, loads the published transcript, rebuilds the reconciliation manifest and prepares a headless review draft. It returns source segments, manifest, draft, and verification metadata. It does not create review decisions, publish, or write files.

`audio_window(session_dir, track, start_seconds, end_seconds)` reads a bounded excerpt of `audio/application.wav` or `audio/microphone.wav` and returns raw mono PCM16 bytes with sample rate and frame bounds. The caller owns audio playback; this module does not open audio devices or write temporary clips. WAVs must be uncompressed mono 16-bit PCM, 1–192000 Hz. The requested duration must be at most 30 seconds and inside the recording. Unsupported formats and symlinked paths are rejected. It does not align tracks or infer correspondence.

## Integrity limitations

Assembly discovery checks published assembly provenance and contributing checkpoints. This adapter does not independently rehash the transcript after discovery, and assumes immutable publication directories are not concurrently altered by an external actor. The audio reader checks paths and opens the final file with `O_NOFOLLOW`, but does not authenticate capture audio against a signed manifest or defend against an attacker concurrently replacing ancestor directories. Use within the trusted local session filesystem; stronger descriptor-relative traversal and source hashing should precede any hostile-filesystem use. Neither audio nor transcript content is sent to network services.

## Validation

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_utterance_review_local_adapter.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

Keep review decisions in the headless service. The future TUI should use this adapter only for verified loading and bounded audio excerpts.
