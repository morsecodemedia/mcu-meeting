"""Non-destructive context diagnostics for lexical reconciliation (1.7B.10F.2).

Not a duplicate verdict or semantic entailment engine. All evidence is lexical.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from processing.reconciliation_semantic_evidence import (
    NEGATIONS, UNITS, _measurements, _numbers, _tokens, evaluate_semantic_evidence,
)

SENSITIVE = frozenset({'negation', 'numeric', 'measurement', 'unit'})


def _sensitive_differences(a, b):
    flags = set()
    if [x for x in a if x in NEGATIONS] != [x for x in b if x in NEGATIONS]:
        flags.add('negation')
    if _numbers(a) != _numbers(b):
        flags.add('numeric')
    if _measurements(a) != _measurements(b):
        flags.add('measurement')
    # Unit-only changes are detectable via measurement tuples.
    if [t for t in a if t in UNITS] != [t for t in b if t in UNITS]:
        flags.add('unit')
    return sorted(flags)


def evaluate_context_evidence(left_text, right_text):
    """Return bounded JSON-safe review signals; never change input or decide duplication.

    'potential_meaning_conflict' requires differing sensitive tokens between
    matching anchors on BOTH sides. Boundary-only differences are not cleared
    as semantically harmless: they remain unmatched-context review signals.
    """
    base = evaluate_semantic_evidence(left_text, right_text)
    left, right = _tokens(left_text), _tokens(right_text)
    # The upstream evaluator enforces a 512-token bound.
    blocks = SequenceMatcher(None, left, right, autojunk=False).get_matching_blocks()
    anchors = [b for b in blocks if b.size]
    interior = []
    boundary = []
    previous = None
    for block in anchors:
        if previous is None:
            if block.a or block.b:
                boundary.append({'left_start_token': 0, 'left_end_token': block.a,
                                 'right_start_token': 0, 'right_end_token': block.b,
                                 'sensitive_differences': _sensitive_differences(left[:block.a], right[:block.b])})
        else:
            a0, b0 = previous.a + previous.size, previous.b + previous.size
            if block.a > a0 or block.b > b0:
                interior.append({'left_start_token': a0, 'left_end_token': block.a,
                                 'right_start_token': b0, 'right_end_token': block.b,
                                 'sensitive_differences': _sensitive_differences(left[a0:block.a], right[b0:block.b])})
        previous = block
    if previous is not None:
        a0, b0 = previous.a + previous.size, previous.b + previous.size
        if a0 < len(left) or b0 < len(right):
            boundary.append({'left_start_token': a0, 'left_end_token': len(left),
                             'right_start_token': b0, 'right_end_token': len(right),
                             'sensitive_differences': _sensitive_differences(left[a0:], right[b0:])})
    elif left or right:
        boundary.append({'left_start_token': 0, 'left_end_token': len(left),
                         'right_start_token': 0, 'right_end_token': len(right),
                         'sensitive_differences': _sensitive_differences(left, right)})

    conflict = any(g['sensitive_differences'] for g in interior)
    boundary_sensitive = any(g['sensitive_differences'] for g in boundary)
    if not base['ordered_phrase']['substantial']:
        status = 'insufficient_alignment'
    elif conflict:
        status = 'potential_meaning_conflict'
    elif boundary:
        status = 'unmatched_context_difference'
    else:
        status = 'shared_phrase_consistent'
    return {
        'schema_version': 1,
        'classification': status,
        'base_evidence': base,
        'context': {'matching_blocks': len(anchors), 'internal_gaps': interior,
                    'boundary_gaps': boundary, 'boundary_sensitive_difference': boundary_sensitive,
                    'internal_sensitive_difference': conflict},
        'limitations': ('Lexical alignment only; boundary differences may change meaning. '
                        'No duplicate verdict, acoustic verification, or automatic suppression.'),
    }
