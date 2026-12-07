"""Exclusive, atomic publication of semantic reconciliation review evidence."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.speaker_attribution_publisher import _exclusive_rename, _sync_dir, _write
from processing.reconciliation_semantic_review_identity import semantic_review_fingerprint

PARENT = 'reconciliation_semantic_review'
STAGING = '.semantic-review-staging-'


def _parent(session_dir, *, create=False):
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid session directory')
    processing = root / 'processing'
    parent = processing / PARENT
    for directory in (processing, parent):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError('Unsafe publication ancestor')
        if create:
            directory.mkdir(exist_ok=True)
    return parent


def _validate_review(identity, review):
    if not isinstance(review, dict) or set(review) != {
        'schema_version', 'assembly_fingerprint', 'candidate_identity_version',
        'scoring_algorithm_version', 'candidate_count', 'contextual_counts',
        'priority_policy', 'records', 'limitations'
    } or review['schema_version'] != 1 or review['assembly_fingerprint'] != identity['assembly_fingerprint'] or review['priority_policy'] != identity['priority_policy']:
        raise ValueError('Invalid semantic review payload')
    rows = review['records']
    if not isinstance(rows, list) or type(review['candidate_count']) is not int or len(rows) != review['candidate_count']:
        raise ValueError('Invalid candidate count')
    seen = set()
    counts = {name: 0 for name in ('potential_meaning_conflict', 'insufficient_alignment',
                                   'unmatched_context_difference', 'shared_phrase_consistent')}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'candidate_id', 'window_index', 'application_segment_id',
             'microphone_segment_id', 'original_classification', 'review_priority',
             'contextual_classification', 'semantic_evidence'}:
            raise ValueError('Invalid candidate record')
        cid = row['candidate_id']
        if not isinstance(cid, str) or len(cid) != 64 or any(c not in '0123456789abcdef' for c in cid) or cid in seen:
            raise ValueError('Invalid candidate identity')
        seen.add(cid)
        status = row['contextual_classification']
        if status not in counts or row['review_priority'] != list(counts).index(status) + 1:
            raise ValueError('Invalid priority')
        if not isinstance(row['semantic_evidence'], dict) or row['semantic_evidence'].get('classification') != status:
            raise ValueError('Invalid context evidence')
        counts[status] += 1
    if review['contextual_counts'] != counts or rows != sorted(rows, key=lambda r: (r['review_priority'], r['window_index'], r['candidate_id'])):
        raise ValueError('Invalid review ordering or counts')
    content = canonical_bytes(review) + b'\n'
    if digest_bytes(content) != identity['semantic_review_sha256']:
        raise ValueError('Semantic review hash mismatch')
    return content


def publish_semantic_review(session_dir, identity, review):
    fingerprint = semantic_review_fingerprint(identity)
    if Path(session_dir).name != identity['session_id']:
        raise ValueError('Session directory mismatch')
    content = _validate_review(identity, review)
    provenance = {'schema_version': 1, 'fingerprint': fingerprint, 'identity': identity,
                  'review_sha256': digest_bytes(content)}
    provenance_bytes = canonical_bytes(provenance) + b'\n'
    parent = _parent(session_dir, create=True)
    destination = parent / fingerprint
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    staging = Path(tempfile.mkdtemp(prefix=STAGING, dir=parent))
    published = False
    try:
        _write(staging / 'review.json', content)
        _write(staging / 'provenance.json', provenance_bytes)
        _sync_dir(staging)
        _exclusive_rename(staging, destination)
        published = True
        _sync_dir(parent)
        return {'fingerprint': fingerprint, 'path': str(destination)}
    finally:
        if not published and staging.exists():
            shutil.rmtree(staging)
