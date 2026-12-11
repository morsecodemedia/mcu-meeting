"""Conservative readable projection of an evidence-preserving MCU transcript.

The main reading lane is NOT a deduplicated or speech-complete transcript:
overlapping microphone passages are retained verbatim in a companion lane.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

VERSION = 1


def canonical(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n').encode('utf-8')


def stamp(seconds):
    ms = round(seconds * 1000)
    return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'


def project(data):
    if not isinstance(data, dict) or not isinstance(data.get('segments'), list):
        raise ValueError('Expected evidence-preserving transcript with segments')
    required = ('session_id', 'assembly_fingerprint', 'human_review_publication_fingerprint')
    if any(not isinstance(data.get(k), str) or not data[k] for k in required):
        raise ValueError('Missing provenance')
    segments = data['segments']
    seen = set()
    for s in segments:
        if not isinstance(s, dict) or not isinstance(s.get('id'), str) or s['id'] in seen:
            raise ValueError('Invalid or duplicate segment ID')
        seen.add(s['id'])
        if s.get('source') not in ('application_audio', 'microphone_audio'):
            raise ValueError('Unsupported source')
        a, b = s.get('start_seconds'), s.get('end_seconds')
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (a, b)) or a < 0 or b <= a:
            raise ValueError('Invalid interval')
        if not isinstance(s.get('text'), str) or not isinstance(s.get('candidate_evidence'), list):
            raise ValueError('Invalid segment text or evidence')
    if data.get('segment_count') != len(segments):
        raise ValueError('Source segment count mismatch')
    ordered = sorted(segments, key=lambda s: (s['start_seconds'], s['end_seconds'], s['id']))
    app = [s for s in ordered if s['source'] == 'application_audio']
    mic = [s for s in ordered if s['source'] == 'microphone_audio']
    # Strict positive overlap. Touching endpoints are not overlap.
    def overlaps_app(s):
        return any(a['start_seconds'] < s['end_seconds'] and s['start_seconds'] < a['end_seconds'] for a in app)
    main_ids = {s['id'] for s in app}
    main_ids.update(s['id'] for s in mic if not overlaps_app(s))
    primary = [s for s in ordered if s['id'] in main_ids]
    companion = [s for s in ordered if s['id'] not in main_ids]
    assert len(primary) + len(companion) == len(segments)
    return {'schema_version': VERSION, 'projection_type': 'two_lane_evidence_preserving',
            'source_session_id': data['session_id'], 'source_assembly_fingerprint': data['assembly_fingerprint'],
            'source_human_review_publication_fingerprint': data['human_review_publication_fingerprint'],
            'source_segment_count': len(segments), 'primary_count': len(primary), 'companion_count': len(companion),
            'primary_segment_ids': [s['id'] for s in primary],
            'companion_segment_ids': [s['id'] for s in companion],
            'limitations': 'Reading lane is not complete speech or deduplicated. Microphone passages overlapping application time remain in companion lane. Timing overlap is not proof of duplicate speech. No speaker inference or text correction.'}


def render(data, projection):
    by_id = {s['id']: s for s in data['segments']}
    out = ['# MCU Meeting — Readable Transcript Projection', '',
           '> **Reading aid, not a reconciled transcript.** The primary lane prefers application audio. Microphone passages overlapping application time appear in the companion lane below; they may contain distinct speech. Both lanes together preserve every source segment.', '',
           f"Session: `{projection['source_session_id']}`  ",
           f"Assembly: `{projection['source_assembly_fingerprint']}`  ",
           f"Human review: `{projection['source_human_review_publication_fingerprint']}`  ",
           f"Source segments: {projection['source_segment_count']} · Primary: {projection['primary_count']} · Companion: {projection['companion_count']}", '',
           '## Primary reading lane', '']
    def add(ids):
        for sid in ids:
            s = by_id[sid]
            evidence = s['candidate_evidence']
            decisions = sorted({e.get('human_decision') for e in evidence if isinstance(e, dict) and isinstance(e.get('human_decision'), str)})
            annotations = ', '.join(decisions) if decisions else 'none'
            out.extend([f"### {stamp(s['start_seconds'])}–{stamp(s['end_seconds'])} · {s['source']} · speaker: {s.get('speaker', 'unresolved')}", '',
                        s['text'] or '*[empty transcription]*', '',
                        f"Source segment: `{sid}` · Human review: {annotations}", ''])
    add(projection['primary_segment_ids'])
    out.extend(['## Companion microphone evidence — overlapping time intervals', '',
                '> These passages are **not discarded or classified as duplicates**. They are separated solely for reading convenience. Consult this lane for speech absent or misrecognized in the primary lane.', ''])
    add(projection['companion_segment_ids'])
    return '\n'.join(out).rstrip() + '\n'


def export(source, output_dir):
    source = Path(source).expanduser().resolve(strict=True)
    target = Path(output_dir).expanduser().absolute()
    if target == source.parent or target == source or target in source.parents:
        raise ValueError('Output must be outside source directory tree')
    if target.is_symlink() or not target.is_dir():
        raise ValueError('Output directory must already exist and must not be a symlink')
    names = ('transcript-readable.md', 'transcript-readable-manifest.json')
    for name in names:
        p = target / name
        if p.exists() or p.is_symlink():
            raise FileExistsError(p)
    raw = source.read_bytes()
    data = json.loads(raw)
    projection = project(data)
    projection['source_json_sha256'] = hashlib.sha256(raw).hexdigest()
    md = render(data, projection).encode('utf-8')
    payloads = ((names[0], md), (names[1], canonical(projection)))
    created = []
    try:
        for name, content in payloads:
            p = target / name
            with p.open('xb') as f:
                f.write(content)
            created.append(p)
    except Exception:
        for p in created:
            p.unlink()
        raise
    return projection


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_json', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(export(args.source_json, args.output_dir), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
