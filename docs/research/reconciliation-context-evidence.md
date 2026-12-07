# MCU Meeting — Context-Aware Reconciliation Evidence (1.7B.10F.2)

## Scope

`processing.reconciliation_context_evidence.evaluate_context_evidence(left_text, right_text)` is a pure, read-only lexical review aid. It calls the existing 10F.1 evaluator unchanged, and uses `difflib.SequenceMatcher(autojunk=False)` to locate matching token blocks and intervening gaps. Inputs are bounded to 512 tokens per segment by 10F.1.

## Outputs

- `base_evidence`: unmodified output of 10F.1, including its broad lexical mismatch flags.
- `context.internal_gaps`: unmatched text **between two matching blocks**; flags for negation, number, measurement, and unit differences.
- `context.boundary_gaps`: unmatched prefixes/suffixes. These may still change meaning; they are not automatically safe.
- `classification`: `shared_phrase_consistent`, `unmatched_context_difference`, `potential_meaning_conflict`, or `insufficient_alignment`.

A `potential_meaning_conflict` requires a sensitive lexical difference between matching anchors and a substantial shared phrase. A boundary-only negation or continuation is flagged as `unmatched_context_difference`, **not** dismissed as harmless. A short or weak match is `insufficient_alignment`. The longest common run alone never establishes semantic equivalence.

## Non-goals

No semantic entailment, cross-source speaker inference, automatic duplicate decisions, transcript rewriting, publication, audio reading, or suppression. The lexical alignment is heuristic and can miss meaning changes in unaligned text, punctuation, negation scope, paraphrases, and tokenization differences. Human/acoustic review remains necessary. Do not use these labels to authorize deletion or merging.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_context_evidence.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

Two regression cases model the reviewed boundary-extension scenarios using synthetic wording only. Do not commit meeting transcripts or listening-review artifacts.
