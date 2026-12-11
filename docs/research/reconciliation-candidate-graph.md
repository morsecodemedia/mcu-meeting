# MCU Meeting 1.7B.10F.11 — Read-only candidate relationship graph

`analyze_verified_candidate_graph(sessions_root, session_id, assembly_fingerprint, publication_fingerprint)` invokes the existing source-verified reconciliation planner and builds an in-memory deterministic graph. `build_candidate_graph(plan)` is a pure helper; its structural checks **do not independently authenticate** a caller-provided plan.

- Nodes: application and microphone transcript segment IDs referenced by candidates.
- Edges: candidate IDs; **not** proven duplicate relationships.
- Components: union-find connected components over candidate edges, sorted by minimum candidate ID.
- Shared nodes: degree greater than one; mark components for joint review.
- Mixed decision nodes: a shared segment participating in both `same_spoken_event` and `distinct_spoken_events` human judgments. These are review flags, **not necessarily contradictions**.
- The output includes the three candidate IDs eligible for duplicate-resolution consideration, when present in source evidence.

The graph covers all manifest candidates, including unreviewed candidates, but does not include transcript segments with no candidate edges. No audio or transcript text is copied into the graph. No transcript editing, publication, merging, or deletion occurs.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -p 'test_reconciliation_candidate_graph.py' -v
.venv/bin/python -m unittest discover -s tests -q
git diff --check
```

## Real-session verification

Use `analyze_verified_candidate_graph` with the already source-verified November assembly and finalized human-review fingerprint. Expected candidate count: 797; expected shared-segment candidate count: 775; expected duplicate-consideration count: 3. Component counts and mixed-decision flags are empirical outputs, not preselected expectations.
