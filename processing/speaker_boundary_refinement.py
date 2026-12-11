"""Read-only uncertainty annotations on MCU grouped turns (no fabricated diarization)."""
import argparse
import hashlib
import json
import re
from pathlib import Path

VERSION = 1
# A second dialogue marker inside a grouped transcription is a possible boundary,
# not proof of a second voice. Do not split text without token-level timing.
INTERNAL_DIALOGUE = re.compile(r'(?<!\w)[.!?]\s+[-\u2014]\s+|\s+[-\u2014]\s+(?=[A-Z])')
EXCHANGE = re.compile(r'\b(?:yeah|yes|no|right|okay|sure)\s*[.!?]\s+(?:yeah|yes|no|right|okay|sure)\b', re.I)


def refine(data):
    if not isinstance(data, dict) or data.get('projection_type') != 'conversational_turn_grouping':
        raise ValueError('Expected grouped transcript')
    turns = data.get('turns')
    if not isinstance(turns, list):
        raise ValueError('Invalid turns')
    seen = set()
    result = []
    flagged = 0
    for i, t in enumerate(turns):
        if not isinstance(t, dict) or not isinstance(t.get('text'), str):
            raise ValueError('Invalid turn')
        ids = t.get('segment_ids')
        if not isinstance(ids, list) or not ids or any(not isinstance(s, str) or not s or s in seen for s in ids):
            raise ValueError('Invalid or repeated segment ID')
        seen.update(ids)
        start, end = t.get('start_seconds'), t.get('end_seconds')
        if type(start) not in (int, float) or type(end) not in (int, float) or not (0 <= start < end < 1e9):
            raise ValueError('Invalid time interval')
        reasons = []
        if INTERNAL_DIALOGUE.search(t['text']):
            reasons.append('internal_dialogue_marker')
        if EXCHANGE.search(t['text']):
            reasons.append('possible_short_exchange')
        if end - start >= 20 and t.get('speaker') == 'SPEAKER_UNKNOWN':
            reasons.append('long_unknown_speaker_passage')
        out = dict(t)
        out['possible_multi_speaker'] = bool(reasons)
        out['boundary_review_reasons'] = reasons
        out['speaker_evidence_level'] = 'unverified' if t.get('speaker') == 'SPEAKER_UNKNOWN' else 'upstream_label_unverified'
        flagged += bool(reasons)
        result.append(out)
    if len(seen) != data.get('segment_count'):
        raise ValueError('Segment accounting mismatch')
    return {**{k: v for k, v in data.items() if k != 'turns'},
            'schema_version': VERSION, 'projection_type': 'speaker_boundary_refinement',
            'source_projection_type': data['projection_type'], 'turns': result,
            'turn_count': len(result), 'flagged_turn_count': flagged,
            'limitations': 'Flags are heuristics, not verified speaker boundaries. No text is split, removed or reattributed. Source speaker IDs are not promoted to verified identities.'}


def render(data):
    lines = ['# MCU Meeting — Speaker Boundary Review', '',
             '> Read-only annotated grouping. Possible multi-speaker flags are not speaker identification.', '',
             f"Turns: {data['turn_count']} · Flagged: {data['flagged_turn_count']} · Segments: {data['segment_count']}", '']
    for lane in ('primary', 'companion'):
        lines += ['## ' + lane.title(), '']
        for t in data['turns']:
            if t['lane'] != lane:
                continue
            lines += [f"### {t['start_seconds']:.2f}–{t['end_seconds']:.2f}s · {t['speaker']}", '',
                      t['text'], '',
                      ('Possible multi-speaker: ' + ', '.join(t['boundary_review_reasons'])) if t['possible_multi_speaker'] else 'Possible multi-speaker: not flagged',
                      'Segments: ' + ', '.join('`'+s+'`' for s in t['segment_ids']),
                      'Human review: ' + (', '.join(t['human_decisions']) if t['human_decisions'] else 'none'), '']
    return '\n'.join(lines).rstrip()+'\n'


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_json', type=Path)
    p.add_argument('--output-dir', type=Path, required=True)
    args = p.parse_args(argv)
    source = args.source_json.expanduser().resolve(strict=True)
    if source.is_symlink() or not source.is_file():
        p.error('Unsafe source')
    dest = args.output_dir.expanduser().absolute()
    if source == dest or dest in source.parents or source in dest.parents or dest.is_symlink():
        p.error('Unsafe destination')
    obj = refine(json.loads(source.read_text()))
    obj['source_json_sha256'] = hashlib.sha256(source.read_bytes()).hexdigest()
    dest.mkdir(parents=True, exist_ok=True)
    outputs = [(dest/'transcript-boundary-review.json', json.dumps(obj, sort_keys=True, indent=2)+'\n'),
               (dest/'transcript-boundary-review.md', render(obj))]
    if any(path.exists() or path.is_symlink() for path, _ in outputs):
        p.error('Refusing to overwrite existing output')
    for path, content in outputs:
        with path.open('x', encoding='utf-8') as f:
            f.write(content)
    print(json.dumps({'turn_count': obj['turn_count'], 'flagged_turn_count': obj['flagged_turn_count'], 'output_dir': str(dest)}))

if __name__ == '__main__':
    main()
