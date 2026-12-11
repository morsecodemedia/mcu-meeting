"""Read-only, conservative grouping of an MCU two-lane transcript projection.

No diarization is inferred. Unknown speakers remain SPEAKER_UNKNOWN.
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path

from processing.readable_transcript import project, canonical, stamp

VERSION = 1
MAX_GAP = 1.5
MAX_TURN_SECONDS = 30.0


def speaker_label(value):
    if not isinstance(value, str) or value.lower() in ('unresolved', 'unknown', 'none', ''):
        return 'SPEAKER_UNKNOWN'
    if re.fullmatch(r'SPEAKER_\d{2,}', value):
        return value
    # Never promote arbitrary labels into verified speaker identities.
    return 'SPEAKER_UNKNOWN'


def decision_set(segment):
    return sorted({e['human_decision'] for e in segment['candidate_evidence']
                   if isinstance(e, dict) and isinstance(e.get('human_decision'), str)})


def group_lane(segments, lane, max_gap=MAX_GAP, max_turn=MAX_TURN_SECONDS):
    if not (math.isfinite(max_gap) and max_gap >= 0 and math.isfinite(max_turn) and max_turn > 0):
        raise ValueError('Invalid grouping limits')
    turns = []
    for s in segments:
        label = speaker_label(s.get('speaker'))
        decisions = decision_set(s)
        # A leading dialogue dash is only a possible speaker boundary; preserve
        # it rather than inferring a new stable speaker identity.
        dialogue_start = bool(re.match(r'^\s*[-—]\s+', s['text']))
        previous = turns[-1] if turns else None
        can_join = (previous is not None and previous['source'] == s['source']
                    and previous['speaker'] == label
                    and 0 <= s['start_seconds'] - previous['end_seconds'] <= max_gap
                    and s['end_seconds'] - previous['start_seconds'] <= max_turn
                    and not dialogue_start and not previous['has_distinct_review']
                    and 'distinct_spoken_events' not in decisions)
        if can_join:
            previous['end_seconds'] = s['end_seconds']
            previous['segment_ids'].append(s['id'])
            previous['texts'].append(s['text'])
            previous['human_decisions'] = sorted(set(previous['human_decisions']) | set(decisions))
            previous['overlap_with_other_source'] |= bool(s.get('overlap_with_other_source'))
        else:
            turns.append({'lane': lane, 'source': s['source'], 'speaker': label,
                          'start_seconds': s['start_seconds'], 'end_seconds': s['end_seconds'],
                          'segment_ids': [s['id']], 'texts': [s['text']],
                          'human_decisions': decisions,
                          'has_distinct_review': 'distinct_spoken_events' in decisions,
                          'overlap_with_other_source': bool(s.get('overlap_with_other_source'))})
    for t in turns:
        t.pop('has_distinct_review')
        t['text'] = ' '.join(p.strip() for p in t.pop('texts') if p.strip())
    return turns


def build(data, projection):
    verified = project(data)
    for key in ('source_session_id', 'source_assembly_fingerprint',
                'source_human_review_publication_fingerprint', 'source_segment_count',
                'primary_segment_ids', 'companion_segment_ids'):
        if projection.get(key) != verified[key]:
            raise ValueError('Projection manifest does not match source transcript')
    by_id = {s['id']: s for s in data['segments']}
    primary = group_lane([by_id[i] for i in verified['primary_segment_ids']], 'primary')
    companion = group_lane([by_id[i] for i in verified['companion_segment_ids']], 'companion')
    turns = primary + companion
    ids = [sid for turn in turns for sid in turn['segment_ids']]
    if len(ids) != len(data['segments']) or set(ids) != set(by_id):
        raise ValueError('Incomplete segment coverage')
    return {'schema_version': VERSION, 'projection_type': 'conversational_turn_grouping',
            'session_id': data['session_id'], 'assembly_fingerprint': data['assembly_fingerprint'],
            'human_review_publication_fingerprint': data['human_review_publication_fingerprint'],
            'segment_count': len(ids), 'primary_turn_count': len(primary),
            'companion_turn_count': len(companion), 'turns': turns,
            'limitations': 'Unknown speakers are not identified. Grouping is based on source continuity, pauses and boundaries, not verified speaker identity. Two lanes remain necessary for full evidence coverage.'}


def render(result):
    out = ['# MCU Meeting — Grouped Conversational Transcript', '',
           '> Reading aid, not a reconciled or speaker-verified transcript. Primary and companion lanes jointly preserve all evidence.', '',
           f"Session: `{result['session_id']}`  ",
           f"Assembly: `{result['assembly_fingerprint']}`  ",
           f"Human review: `{result['human_review_publication_fingerprint']}`  ",
           f"Segments: {result['segment_count']} · Primary turns: {result['primary_turn_count']} · Companion turns: {result['companion_turn_count']}", '']
    for lane, title in (('primary', 'Primary reading lane'), ('companion', 'Companion microphone evidence — overlapping time')):
        out.extend(['## ' + title, ''])
        if lane == 'companion':
            out.extend(['> Overlapping microphone text may contain distinct speech; it has not been deleted or classified as duplicate.', ''])
        for turn in result['turns']:
            if turn['lane'] != lane:
                continue
            out.extend([f"### {stamp(turn['start_seconds'])}–{stamp(turn['end_seconds'])} · {turn['speaker']} · {turn['source']}", '',
                        turn['text'] or '*[empty transcription]*', '',
                        f"Segments: {', '.join('`'+i+'`' for i in turn['segment_ids'])}",
                        f"Human review: {', '.join(turn['human_decisions']) if turn['human_decisions'] else 'none'}", ''])
    return '\n'.join(out).rstrip() + '\n'


def export(source_json, source_manifest, output_dir):
    source = Path(source_json).expanduser().resolve(strict=True)
    manifest = Path(source_manifest).expanduser().resolve(strict=True)
    dest = Path(output_dir).expanduser().absolute()
    if dest.is_symlink() or not dest.is_dir() or dest == source.parent or dest == manifest.parent:
        raise ValueError('Output must be a separate existing directory')
    names = ('transcript-grouped.md', 'transcript-grouped.json')
    if any((dest / n).exists() or (dest / n).is_symlink() for n in names):
        raise FileExistsError('Refusing to overwrite existing output')
    source_bytes = source.read_bytes()
    projection = json.loads(manifest.read_bytes())
    if projection.get('source_json_sha256') != hashlib.sha256(source_bytes).hexdigest():
        raise ValueError('Source checksum mismatch')
    result = build(json.loads(source_bytes), projection)
    result['source_json_sha256'] = hashlib.sha256(source_bytes).hexdigest()
    result['source_projection_sha256'] = hashlib.sha256(manifest.read_bytes()).hexdigest()
    created = []
    try:
        for name, content in ((names[0], render(result).encode()), (names[1], canonical(result))):
            p = dest / name
            with p.open('xb') as f:
                f.write(content)
            created.append(p)
    except Exception:
        for p in created:
            p.unlink()
        raise
    return {'segment_count': result['segment_count'], 'primary_turn_count': result['primary_turn_count'],
            'companion_turn_count': result['companion_turn_count'], 'output_dir': str(dest)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_json', type=Path)
    parser.add_argument('--projection-manifest', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(export(args.source_json, args.projection_manifest, args.output_dir), indent=2))


if __name__ == '__main__':
    main()
