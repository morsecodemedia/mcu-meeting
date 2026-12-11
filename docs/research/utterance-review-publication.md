# MCU Meeting 1.7B.10F.7C.3 — Durable human review publication

A TUI JSON export is a **draft**. Only an explicit call to `finalize_utterance_review(root, session_id, assembly_fingerprint, export, confirm=True)` publishes it. This requires an existing source-verified assembly, reconstructs all decisions using the headless service, and compares the entire export. Unresolved candidates remain unresolved.

Publication path: `sessions/<session_id>/processing/utterance_review/<fingerprint>/` containing canonical `review.json` and `provenance.json`. The identity binds session UUID, assembly fingerprint, exact transcript bytes SHA-256, canonical candidate-manifest SHA-256, and canonical review SHA-256. Publication is staged, synced, and exclusively renamed without overwriting. Repeating finalization verifies and reuses the existing artifact; changing a decision produces a new fingerprint.

`verify_utterance_review(path, fingerprint)` checks publication integrity (`publication_verified`). Passing `transcript_path=...` also checks transcript bytes, regenerates the candidate manifest, reconstructs all review decisions, and requires exact export equality (`source_verified`). `discover_utterance_reviews(session_dir)` classifies stored publications without modifying them.

**Security and meaning:** This is source-consistency verification, not a digital signature or proof of acoustic correctness. The session filesystem is assumed trusted against concurrent hostile mutation. Neither review nor publication changes transcript segments, audio, or reconciliation classifications. Source verification requires the original assembly to be authenticated separately; the finalizer does so through the verified local adapter. A browser/TUI should never call finalization merely on export: request explicit user confirmation.

**Suggested validation:** run focused tests, full regression, `git diff --check`, and an isolated temporary-session publication/reuse/revision check before writing to the original session. Do not commit until gates pass.
