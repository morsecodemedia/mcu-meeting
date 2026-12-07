# MCU Meeting 1.7B.10F.4 — Immutable semantic review publication

Status: experimental; requires workstation regression and session verification before acceptance.

## Contract

- `semantic_review_identity(session_id, assembly_fingerprint, transcript_sha256, candidate_manifest_sha256, semantic_review_sha256)` creates a canonical identity. SHA-256 fields are lowercase hex. `semantic_review_sha256` hashes canonical JSON with a trailing newline.
- `semantic_review_fingerprint(identity)` hashes the canonical identity. Algorithm version 1 and `lexical_review_priority_v1` are pinned.
- `publish_semantic_review(session_dir, identity, review)` validates identity and payload, stages canonical `review.json` and `provenance.json`, then uses the existing exclusive atomic rename and directory sync helpers. Existing destinations are never replaced. A failure before publication cleans its own staging directory.
- `verify_semantic_review(directory, fingerprint, *, expected_identity=None, source_paths=None)` checks canonical files, payload and provenance integrity, and the fingerprint. When both `source_paths={'transcript': ..., 'candidate_manifest': ...}` are provided, it checks their raw SHA-256 and recomputes the manifest and semantic view; this establishes consistency with those supplied sources, **not independent authenticity** of the assembly. The caller must separately verify the immutable assembly publication and provenance before trusting `source_verified`.
- `discover_semantic_reviews(session_dir)` classifies complete, corrupt, incomplete-staging and unknown entries without modifying them.

Publication directory: `<session>/processing/reconciliation_semantic_review/<fingerprint>/`.

## Limits

No reconciliation decision, transcript rewrite, audio analysis, or duplicate suppression. Source-path verification must not be treated as a trust anchor: maliciously replaced source files and a newly constructed matching identity could still be internally consistent. No publication should occur without verified upstream assembly and manifest inputs. Published review records are not human approvals.

## Validation

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_semantic_review_publication.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```
