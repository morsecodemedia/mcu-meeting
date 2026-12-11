"""Read-only candidate relationship graph over a validated reconciliation plan.

Graph edges represent *candidate relationships*, not proven identical utterances.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from processing.reconciliation_decision_planner import plan_verified_reconciliation

DISPOSITIONS = frozenset((
    'duplicate_resolution_consideration', 'preserve_both', 'requires_review'))


def build_candidate_graph(plan):
    """Build a deterministic graph from an already validated planner result.

    This pure function checks structural consistency, not source authenticity.
    Call analyze_verified_candidate_graph for source-bound use.
    """
    if not isinstance(plan, dict) or not isinstance(plan.get('records'), list):
        raise ValueError('Invalid reconciliation plan')
    if plan.get('schema_version') != 1 or plan.get('candidate_count') != len(plan['records']):
        raise ValueError('Invalid plan counts')
    if not isinstance(plan.get('assembly_fingerprint'), str) or not isinstance(plan.get('publication_fingerprint'), str):
        raise ValueError('Missing provenance')
    rows = plan['records']
    edges = {}
    incidence = defaultdict(set)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid candidate record')
        cid = row.get('candidate_id')
        a, m = row.get('application_segment_id'), row.get('microphone_segment_id')
        if not all(isinstance(x, str) and x for x in (cid, a, m)) or cid in edges or a == m:
            raise ValueError('Invalid or duplicate candidate identity')
        if not a.startswith('application_audio:') or not m.startswith('microphone_audio:'):
            raise ValueError('Incorrect segment source')
        if row.get('disposition') not in DISPOSITIONS:
            raise ValueError('Invalid disposition')
        decision = row.get('human_decision')
        expected = {'same_spoken_event': 'duplicate_resolution_consideration',
                    'distinct_spoken_events': 'preserve_both',
                    None: 'requires_review'}
        if decision not in expected or expected[decision] != row['disposition']:
            raise ValueError('Decision/disposition mismatch')
        edges[cid] = row
        incidence[a].add(cid)
        incidence[m].add(cid)
    if sum(r['human_decision'] is not None for r in rows) != plan.get('decision_count'):
        raise ValueError('Decision count mismatch')
    if sum(r.get('review_scope') == 'selected' for r in rows) != plan.get('selected_count'):
        raise ValueError('Selection count mismatch')
    counts = Counter(r['disposition'] for r in rows)
    if any(plan.get('disposition_counts', {}).get(k) != counts[k] for k in DISPOSITIONS):
        raise ValueError('Disposition count mismatch')
    for cid, row in edges.items():
        related = sorted((incidence[row['application_segment_id']] |
                          incidence[row['microphone_segment_id']]) - {cid})
        if row.get('shared_segment_candidate_ids') != related:
            raise ValueError('Shared-segment evidence mismatch')
    shared_count = sum(bool(r['shared_segment_candidate_ids']) for r in rows)
    if shared_count != plan.get('shared_segment_candidate_count'):
        raise ValueError('Shared-segment count mismatch')

    # Union-find over segment nodes. No transcript text or audio is copied.
    parent = {node: node for node in incidence}
    def find(node):
        while parent[node] != node:
            parent[node] = parent[parent[node]]
            node = parent[node]
        return node
    for cid in sorted(edges):
        r = edges[cid]
        a, b = r['application_segment_id'], r['microphone_segment_id']
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    groups = defaultdict(lambda: {'nodes': [], 'edges': []})
    for node in sorted(incidence):
        groups[find(node)]['nodes'].append(node)
    for cid in sorted(edges):
        groups[find(edges[cid]['application_segment_id'])]['edges'].append(cid)

    components = []
    for group in groups.values():
        ids = sorted(group['edges'])
        dispositions = Counter(edges[c]['disposition'] for c in ids)
        shared_nodes = sorted(n for n in group['nodes'] if len(incidence[n]) > 1)
        # Mixed judgments on adjacent edges are a review flag, NOT a contradiction:
        # different pairs can legitimately receive different judgments.
        competing = sorted(n for n in group['nodes'] if {
            edges[c]['human_decision'] for c in incidence[n] if edges[c]['human_decision'] is not None
        } == {'same_spoken_event', 'distinct_spoken_events'})
        components.append({
            'component_id': min(ids),
            'segment_ids': sorted(group['nodes']),
            'candidate_ids': ids,
            'segment_count': len(group['nodes']),
            'candidate_count': len(ids),
            'shared_segment_ids': shared_nodes,
            'mixed_decision_segment_ids': competing,
            'disposition_counts': {k: dispositions[k] for k in sorted(DISPOSITIONS)},
            'requires_joint_review': bool(shared_nodes),
        })
    components.sort(key=lambda c: c['component_id'])
    flagged = sorted({c for comp in components for n in comp['mixed_decision_segment_ids'] for c in incidence[n]})
    considerations = sorted({c for c, r in edges.items() if r['disposition'] == 'duplicate_resolution_consideration'})
    return {
        'schema_version': 1,
        'policy': 'candidate_relationship_graph_v1',
        'assembly_fingerprint': plan['assembly_fingerprint'],
        'publication_fingerprint': plan['publication_fingerprint'],
        'candidate_count': len(edges),
        'connected_segment_count': len(incidence),
        'component_count': len(components),
        'shared_segment_candidate_count': shared_count,
        'mixed_decision_candidate_ids': flagged,
        'duplicate_consideration_candidate_ids': considerations,
        'components': components,
        'limitations': ('Candidate edges represent possible relationships, not proven duplicates. '
                        'Mixed decisions on a shared segment require joint review but are not necessarily contradictory. '
                        'Unconnected transcript segments are not represented. No edits, merges, deletion or publication.'),
    }


def analyze_verified_candidate_graph(sessions_root, session_id, assembly_fingerprint, publication_fingerprint):
    """Verify upstream assembly/publication using the existing planner, then graph."""
    plan = plan_verified_reconciliation(sessions_root, session_id,
                                        assembly_fingerprint, publication_fingerprint)
    return build_candidate_graph(plan)
