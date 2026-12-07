"""Conservative, read-only lexical evidence for reconciliation review.

This module never decides that segments are duplicates. Lexical diagnostics are
not a substitute for audio, timing, or human review.
"""
from __future__ import annotations

import re
from collections import Counter

TOKEN = re.compile(r"[^\W_]+(?:['’][^\W_]+)*", re.UNICODE)
NUMBER = re.compile(r"^[0-9]+(?:[.,][0-9]+)*$")
NEGATIONS = frozenset({"no", "not", "never", "without", "cannot", "can't", "don't", "doesn't", "didn't", "won't", "isn't", "wasn't", "shouldn't", "couldn't", "wouldn't"})
UNITS = frozenset({"mg", "g", "kg", "mcg", "ug", "µg", "μg", "ml", "l", "mm", "cm", "m", "km", "ms", "s", "hz", "khz", "mhz", "ghz", "mb", "gb", "tb", "mbps", "mmol", "mol", "kw", "mw", "pa", "mpa", "%"})


def _tokens(text):
    if not isinstance(text, str):
        raise ValueError("Transcript text must be a string")
    return [t.group().replace("’", "'").casefold() for t in TOKEN.finditer(text)]


def _numbers(tokens):
    return Counter(t for t in tokens if NUMBER.fullmatch(t))


def _measurements(tokens):
    return Counter((tokens[i], tokens[i + 1]) for i in range(len(tokens) - 1)
                   if NUMBER.fullmatch(tokens[i]) and tokens[i + 1] in UNITS)


def _longest_common_run(a, b):
    # Bounded input prevents unbounded quadratic work on malformed transcripts.
    previous = [0] * (len(b) + 1)
    best = (0, 0, 0)
    for i, left in enumerate(a, 1):
        current = [0] * (len(b) + 1)
        for j, right in enumerate(b, 1):
            if left == right:
                current[j] = previous[j - 1] + 1
                length = current[j]
                if length > best[0]:
                    best = (length, i - length, j - length)
        previous = current
    return best


def evaluate_semantic_evidence(left_text, right_text):
    """Return JSON-compatible diagnostics; never return a duplicate verdict.

    Differences are *potential* semantic conflicts. Token checks are deliberately
    conservative and do not claim to understand scope, dosage, or speaker intent.
    """
    a, b = _tokens(left_text), _tokens(right_text)
    if len(a) > 512 or len(b) > 512:
        raise ValueError("Transcript segment exceeds 512-token evidence bound")
    na, nb = Counter(t for t in a if t in NEGATIONS), Counter(t for t in b if t in NEGATIONS)
    qa, qb = _numbers(a), _numbers(b)
    ma, mb = _measurements(a), _measurements(b)
    ua = Counter(unit for _, unit in ma.elements())
    ub = Counter(unit for _, unit in mb.elements())
    run, ia, ib = _longest_common_run(a, b)
    # Three tokens and twelve letters exclude trivial yes/no matches.
    substantial = run >= 3 and len(''.join(a[ia:ia + run])) >= 12
    reasons = []
    if na != nb:
        reasons.append("negation_token_mismatch")
    if qa != qb:
        reasons.append("numeric_token_mismatch")
    if ma != mb and (ma or mb):
        reasons.append("measurement_pair_mismatch")
    if ua != ub and (ua or ub):
        reasons.append("measurement_unit_mismatch")
    if not substantial:
        reasons.append("insufficient_ordered_phrase_evidence")
    if min(len(a), len(b)) < 3:
        reasons.append("short_utterance")
    return {
        "schema_version": 1,
        "reasons": reasons,
        "review_flags": {
            "negation_mismatch": na != nb,
            "numeric_mismatch": qa != qb,
            "measurement_mismatch": ma != mb,
            "unit_mismatch": ua != ub,
        },
        "ordered_phrase": {
            "token_count": run,
            "left_start_token": ia if run else None,
            "right_start_token": ib if run else None,
            "substantial": substantial,
        },
        "limitations": "Lexical review signals only; no semantic entailment or duplicate decision",
    }
