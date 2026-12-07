"""Read-only targeted two-second microphone evidence (1.7B.10E.3C)."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import wave

from processing.microphone_session_evidence import _regular, _hash_file, _audio_info, _read_frames, _write_new
from processing.microphone_measurements import measure_microphone_window

# Human-reviewed eight-second parents; labels describe whole parents, NOT children.
TARGETS = {
    'window-000028': 'local_voice_plus_remote_leakage',
    'window-000029': 'local_voice_plus_remote_leakage',
    'window-000117': 'remote_leakage_plus_keyboard_noise',
    'window-000118': 'remote_leakage_plus_keyboard_noise',
    'window-000128': 'remote_leakage_plus_keyboard_noise',
    'window-000129': 'remote_leakage_plus_keyboard_noise',
    'window-000172': 'remote_leakage_plus_keyboard_noise',
    'window-000174': 'remote_leakage_plus_keyboard_noise',
    'window-000179': 'remote_leakage_plus_keyboard_noise',
    'window-000180': 'remote_leakage_plus_keyboard_noise',
}


def _validate_manifest(manifest):
    if not isinstance(manifest, dict) or not isinstance(manifest.get('windows'), list):
        raise ValueError('Invalid temporal review manifest')
    hashes = manifest.get('source_sha256')
    if not isinstance(hashes, dict) or set(hashes) != {'application', 'microphone'}:
        raise ValueError('Invalid source hashes')
    if any(not isinstance(v, str) or len(v) != 64 or any(c not in '0123456789abcdef' for c in v) for v in hashes.values()):
        raise ValueError('Invalid SHA-256')
    by_id = {}
    for row in manifest['windows']:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str) or row['id'] in by_id:
            raise ValueError('Duplicate or invalid parent ID')
        by_id[row['id']] = row
    if not set(TARGETS) <= set(by_id):
        raise ValueError('Missing required reviewed parent windows')
    for wid in TARGETS:
        row = by_id[wid]
        start, end = row.get('start_seconds'), row.get('end_seconds')
        if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            raise ValueError('Invalid parent timestamps')
        import math
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or abs((end-start)-8.0) > 1e-6:
            raise ValueError('Expected eight-second parents')
    return by_id, hashes


def analyze_targeted(application_path, microphone_path, manifest):
    """Analyze exactly 40 child windows, without writing or changing input data."""
    by_id, expected = _validate_manifest(manifest)
    app, mic = _regular(application_path), _regular(microphone_path)
    if app.resolve() == mic.resolve():
        raise ValueError('Distinct WAVs required')
    before = {'application': _hash_file(app), 'microphone': _hash_file(mic)}
    if before != expected:
        raise ValueError('Audio hashes differ from review manifest')
    records = []
    with wave.open(str(app), 'rb') as aw, wave.open(str(mic), 'rb') as mw:
        ai, mi = _audio_info(aw), _audio_info(mw)
        if ai['sample_rate'] != mi['sample_rate']:
            raise ValueError('Mismatched sample rates')
        rate = ai['sample_rate']
        frames = 2 * rate
        common = min(ai['frames'], mi['frames'])
        for wid in sorted(TARGETS, key=lambda k: (by_id[k]['start_seconds'], k)):
            row = by_id[wid]
            first = round(row['start_seconds'] * rate)
            last = round(row['end_seconds'] * rate)
            if last-first != 4*frames or last > common:
                raise ValueError('Parent interval is not four exact two-second windows')
            for index in range(4):
                offset = first + index*frames
                child_id = f'{wid}:sub-{index}'
                result = measure_microphone_window(_read_frames(aw, offset, frames),
                                                   _read_frames(mw, offset, frames), rate,
                                                   source_ref=child_id)
                records.append({'id': child_id, 'parent_id': wid,
                                'parent_review_category': TARGETS[wid],
                                'start_frame': offset, 'end_frame': offset+frames,
                                'start_seconds': offset/rate,
                                'end_seconds': (offset+frames)/rate,
                                'result': result})
    if {'application': _hash_file(app), 'microphone': _hash_file(mic)} != before:
        raise ValueError('Source WAV changed during analysis')
    return {'schema_version': 1, 'method': 'targeted_two_second_subwindows_v1',
            'session_id': manifest.get('session_id'), 'source_sha256': before,
            'sample_rate': rate, 'counts': dict(sorted(Counter(
                x['result']['evaluation']['classification'] for x in records).items())),
            'windows': records,
            'limitations': 'Parent labels are context only, never child ground truth; nominal timebase only'}


def select_review(report, *, count=10):
    """Select informative children; never assign inferred human labels."""
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 40:
        raise ValueError('Invalid review count')
    rows = report['windows']
    if len(rows) != 40 or len({r['id'] for r in rows}) != 40:
        raise ValueError('Expected 40 unique subwindows')
    # Prioritize changed acoustic classification relative to the parent's
    # eight-second acoustic class, if present; otherwise prioritize uncertain
    # children. Ensure both human-reviewed parent categories are represented.
    by_parent = {}
    for row in rows:
        by_parent.setdefault(row['parent_id'], []).append(row)
    if set(by_parent) != set(TARGETS):
        raise ValueError('Unexpected parent set')
    selected = []
    selected_ids = set()
    # One child per parent first; then additional children by deterministic rank.
    for parent in sorted(by_parent, key=lambda p: (by_parent[p][0]['start_seconds'], p)):
        candidates = sorted(by_parent[parent], key=lambda r: (
            r['result']['evaluation']['classification'] != 'mixed_or_uncertain',
            r['start_seconds'], r['id']))
        row = candidates[0]
        selected.append(row)
        selected_ids.add(row['id'])
    if count < len(selected):
        # Preserve category representation when requesting fewer than ten.
        selected = [r for r in selected if r['parent_review_category'] == 'local_voice_plus_remote_leakage'][:min(2,count)] + [r for r in selected if r['parent_review_category'] != 'local_voice_plus_remote_leakage'][:max(0,count-2)]
    else:
        for row in sorted(rows, key=lambda r: (r['result']['evaluation']['classification'] != 'mixed_or_uncertain', r['start_seconds'], r['id'])):
            if len(selected) >= count:
                break
            if row['id'] not in selected_ids:
                selected.append(row)
                selected_ids.add(row['id'])
    selected.sort(key=lambda r: (r['start_seconds'], r['id']))
    return {'schema_version': 1, 'session_id': report['session_id'],
            'source_sha256': dict(report['source_sha256']),
            'selection_method': 'one_per_parent_uncertainty_first_v1',
            'limitations': 'Unlabeled child windows; parent listening labels do not transfer',
            'windows': [{'id': r['id'], 'parent_id': r['parent_id'],
                         'start_seconds': r['start_seconds'], 'end_seconds': r['end_seconds'],
                         'acoustic_classification': r['result']['evaluation']['classification'],
                         'human_review': None} for r in selected]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('application_wav', type=Path)
    parser.add_argument('microphone_wav', type=Path)
    parser.add_argument('--manifest', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--review-output', required=True, type=Path)
    parser.add_argument('--review-count', type=int, default=10)
    args = parser.parse_args(argv)
    paths = [args.output, args.review_output]
    if args.output.resolve() == args.review_output.resolve():
        parser.error('Output paths must differ')
    for output in paths:
        if output.exists() or output.is_symlink() or output.parent.resolve() in (args.application_wav.parent.resolve(), args.microphone_wav.parent.resolve()):
            parser.error('Unsafe or existing output')
    manifest = json.loads(_regular(args.manifest).read_text(encoding='utf-8'))
    report = analyze_targeted(args.application_wav, args.microphone_wav, manifest)
    review = select_review(report, count=args.review_count)
    _write_new(args.output, report)
    _write_new(args.review_output, review)
    print(json.dumps({'windows': len(report['windows']), 'review_windows': len(review['windows']), 'counts': report['counts']}, sort_keys=True))


if __name__ == '__main__':
    main()
