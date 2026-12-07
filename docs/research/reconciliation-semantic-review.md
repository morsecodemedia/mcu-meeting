# MCU Meeting — Semantic reconciliation review integration (1.7B.10F.3)

## Scope

`processing.reconciliation_semantic_review.build_semantic_review(manifest, segments)` returns a **read-only, diagnostic-only** candidate review view. `manifest` must be the unmodified result of `build_review_manifest(assembly_fingerprint, segments)`. The function recomputes and compares the entire candidate manifest before enriching it. It never edits, publishes, resolves, or removes transcript evidence.

This integrates with **cross-source candidate review**, not `build_reconciliation_report`, which handles a different set of assembly findings and human review decisions.

## Output

Each record preserves the original candidate ID, source segment IDs, review window index, and original candidate classification, and includes the complete 10F.2 contextual diagnostic (which embeds 10F.1 semantic evidence). No meeting dialogue is included in the view. Records are ordered by priority, then review window and candidate ID.

Priority (lower number first): 1 `potential_meaning_conflict`, 2 `insufficient_alignment`, 3 `unmatched_context_difference`, 4 `shared_phrase_consistent`. These are *review scheduling hints*, not probabilities, speaker attribution, or duplicate verdicts. An unmatched boundary may still alter meaning. No candidate is discarded.

## Integrity and limitations

The source manifest is validated by recomputing it from supplied segments, including IDs, timing, scoring, ownership and classification. This is an **in-memory consistency check**, not cryptographic authentication of transcript text. A different transcript with identical candidate structure could pass and change semantic evidence. Durable publication requires upstream assembly verification, content hashes, review provenance, and a canonical publication fingerprint; not implemented here.

The evaluator inherits 10F.1's 512-token-per-segment bound and 10F.2's lexical limitations. Never use priority to automatically suppress, merge, or rewrite speech. Audio review and human decisions remain separate.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_semantic_review.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

Run on the 797-pair real-session assembly only after verifying its published fingerprint and source provenance. Do not commit meeting-derived transcript content or reports.
