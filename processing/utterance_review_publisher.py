"""Atomic no-replace storage for explicitly finalized human-review exports."""
from __future__ import annotations
import shutil
import tempfile
from pathlib import Path
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.speaker_attribution_publisher import _exclusive_rename, _sync_dir, _write
from processing.utterance_review_identity import utterance_review_fingerprint

STAGING = '.utterance-review-staging-'

def _parent(session_dir, *, create=False):
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid session directory')
    parent = root / 'processing'
    target = parent / 'utterance_review'
    for directory in (parent, target):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError('Unsafe publication ancestor')
        if create:
            directory.mkdir(exist_ok=True)
    return target

def _payload(identity, review):
    if not isinstance(review, dict) or review.get('schema_version') != 1 or review.get('assembly_fingerprint') != identity['assembly_fingerprint']:
        raise ValueError('Invalid review payload')
    if not isinstance(review.get('selected_candidate_ids'), list) or not isinstance(review.get('decisions'), list) or not isinstance(review.get('records'), list):
        raise ValueError('Invalid review structure')
    if review['selected_candidate_ids'] != sorted(set(review['selected_candidate_ids'])) or len(review['records']) != len(review['selected_candidate_ids']):
        raise ValueError('Invalid selected candidates')
    if [r.get('candidate_id') for r in review['records']] != review['selected_candidate_ids']:
        raise ValueError('Noncanonical review records')
    if [d.get('candidate_id') for d in review['decisions']] != sorted(set(d.get('candidate_id') for d in review['decisions'])):
        raise ValueError('Invalid decision order')
    if any(d['candidate_id'] not in review['selected_candidate_ids'] for d in review['decisions']):
        raise ValueError('Decision outside scope')
    raw = canonical_bytes(review) + b'\n'
    if digest_bytes(raw) != identity['review_sha256']:
        raise ValueError('Review content hash mismatch')
    return raw

def publish_utterance_review(session_dir, identity, review):
    fp = utterance_review_fingerprint(identity)
    if Path(session_dir).name != identity['session_id']:
        raise ValueError('Session directory mismatch')
    content = _payload(identity, review)
    provenance = {'schema_version': 1, 'fingerprint': fp, 'identity': identity,
                  'review_sha256': digest_bytes(content)}
    parent = _parent(session_dir, create=True)
    dest = parent / fp
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    staging = Path(tempfile.mkdtemp(prefix=STAGING, dir=parent))
    published = False
    try:
        _write(staging / 'review.json', content)
        _write(staging / 'provenance.json', canonical_bytes(provenance) + b'\n')
        _sync_dir(staging)
        _exclusive_rename(staging, dest)
        published = True
        _sync_dir(parent)
        return {'fingerprint': fp, 'path': str(dest)}
    finally:
        if not published and staging.exists():
            shutil.rmtree(staging)
