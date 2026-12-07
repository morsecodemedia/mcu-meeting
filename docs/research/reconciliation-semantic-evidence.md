# MCU Meeting — Semantic-safe reconciliation evidence (1.7B.10F.1)

## Status

Experimental pure-Python diagnostics. This module does **not** modify assembly,
reconciliation decisions, speaker identities, source artifacts, or published views.

## API

`evaluate_semantic_evidence(left_text, right_text)` accepts two transcript text
strings and returns a JSON-compatible mapping with `schema_version`, `reasons`,
`review_flags`, `ordered_phrase`, and `limitations`.

- Negation mismatch: unequal multisets of explicit negation tokens.
- Numeric mismatch: unequal multisets of numeric tokens; numbers are not normalized.
- Measurement mismatch: unequal adjacent number/unit pairs.
- Unit mismatch: unequal unit multisets **in number/unit pairs**.
- Ordered phrase: longest contiguous token run; substantial requires at least
  three tokens and twelve characters. A short repeated response such as "yes"
  is never enough to establish a duplicate.
- Input bounded at 512 tokens per segment; no file or network I/O.

## Caveats

This is **not** semantic understanding. Different negation counts can reflect
legitimate discourse; identical counts can conceal different negation scope.
Numeric formatting, punctuation, range notation, spoken numbers, and implicit
units can yield missed or spurious flags. Lexical overlap does not prove a replay.
The output must remain *advisory* and be combined with source-aware timing,
acoustic evidence, and human review. Do not auto-deduplicate, suppress, or rename
transcript content based on this output.

James's Transcriber was a design reference; no source code was copied.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_semantic_evidence.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

No production module is changed in this milestone.
