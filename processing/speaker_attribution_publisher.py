"""Immutable macOS attribution publication; never replace an existing result."""
from __future__ import annotations

import ctypes
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

from processing.speaker_attribution_identity import (attribution_fingerprint,
    canonical_bytes, digest_bytes, validate_sha)

RENAME_EXCL = 4


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path, data):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _exclusive_rename(src, dst):
    if sys.platform != 'darwin':
        raise RuntimeError('Exclusive publication requires macOS')
    libc = ctypes.CDLL(None, use_errno=True)
    rename = libc.renameatx_np
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int,
                       ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-2, os.fsencode(src), -2, os.fsencode(dst), RENAME_EXCL):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(dst))


def _safe_parent(session_dir):
    root = Path(session_dir)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid session directory')
    processing = root / 'processing'
    parent = processing / 'speaker_attribution'
    for directory in (processing, parent):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError('Invalid attribution ancestor')
        directory.mkdir(exist_ok=True)
    return parent


def publish_attribution(session_dir, identity, attribution):
    """Publish attribution.json + provenance.json in one no-replace directory."""
    fingerprint = attribution_fingerprint(identity)
    if not isinstance(attribution, dict) or not isinstance(attribution.get('attributions'), list):
        raise ValueError('Invalid attribution payload')
    if attribution.get('reviewed_clusters') != identity['reviewed_clusters'] or attribution.get('mixed_clusters') != identity['mixed_clusters'] or attribution.get('thresholds') != identity['thresholds']:
        raise ValueError('Attribution does not match identity')
    if len({x.get('segment_id') for x in attribution['attributions'] if isinstance(x, dict)}) != len(attribution['attributions']):
        raise ValueError('Duplicate attribution segments')
    content = canonical_bytes(attribution) + b'\n'
    provenance = {
        'schema_version': 1,
        'session_id': identity['session_id'],
        'attribution_fingerprint': fingerprint,
        'identity': identity,
        'attribution_sha256': digest_bytes(content),
    }
    provenance_bytes = canonical_bytes(provenance) + b'\n'
    parent = _safe_parent(session_dir)
    destination = parent / fingerprint
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    staging = Path(tempfile.mkdtemp(prefix='.attribution-staging-', dir=parent))
    published = False
    try:
        _write(staging / 'attribution.json', content)
        _write(staging / 'provenance.json', provenance_bytes)
        _sync_dir(staging)
        _exclusive_rename(staging, destination)
        published = True
        _sync_dir(parent)
        for name, expected in [('attribution.json', content), ('provenance.json', provenance_bytes)]:
            if (destination / name).read_bytes() != expected:
                raise ValueError('Published artifact mismatch')
        return {'fingerprint': fingerprint, 'path': str(destination),
                'checksums': {'attribution.json': digest_bytes(content),
                              'provenance.json': digest_bytes(provenance_bytes)}}
    finally:
        if not published and staging.exists():
            shutil.rmtree(staging)
