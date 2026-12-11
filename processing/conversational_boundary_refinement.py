"""Read-only, evidence-conservative conversational boundary proposals.

Input: speaker_boundary_refinement JSON. No invented timestamps or speaker IDs.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

VERSION = 1
# Explicit mid-text dash followed by a lexical utterance; conservative by design.
DIALOGUE = re.compile(r'(?<=[.!?])\s+(?=-\s+(?:[A-Z][a-z]|I\b|Yeah\b|No\b|Okay\b|So\b))')

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))

def validate(data):
    if not isinstance(data, dict) or data.get('projection_type') != 'speaker_boundary_refinement' or not isinstance(data.get('turns'), list):
        raise ValueError('Expected speaker_boundary_refinement report')
    turns = data['turns']
    if len(turns) != data.get('turn_count'):
        raise ValueError('Turn count mismatch')
    ids = []
    for t in turns:
        if not isinstance(t, dict) or not isinstance(t.get('text'), str) or not isinstance(t.get('segment_ids'), list) or not t['segment_ids']:
            raise ValueError('Malformed turn')
        if t.get('lane') not in ('primary', 'companion') or t.get('source') not in ('application_audio', 'microphone_audio'):
            raise ValueError('Invalid lane/source')
        if any(not isinstance(s, str) or not s.startswith(t['source'] + ':') for s in t['segment_ids']):
            raise ValueError('Invalid source segment IDs')
        if not isinstance(t.get('start_seconds'), (int,float)) or not isinstance(t.get('end_seconds'), (int,float)) or t['end_seconds'] <= t['start_seconds']:
            raise ValueError('Invalid timing')
        ids.extend(t['segment_ids'])
    if len(ids) != len(set(ids)) or len(ids) != data.get('segment_count'):
        raise ValueError('Segment conservation failed')
    return ids

def refine(data):
    ids = validate(data)
    proposals = []
    lines = ['# Conversational transcript — boundary refinement', '',
             '> Read-only presentation. Soft breaks are not verified speaker changes; all original turn times and speaker labels remain authoritative.', '']
    for index, turn in enumerate(data['turns']):
        text = turn['text']
        parts = DIALOGUE.split(text)
        # No timestamps can be assigned to text-only parts.
        if len(parts) > 1 and DIALOGUE.sub('', text) != ''.join(parts):
            raise ValueError('Text conservation failed')
        reasons = list(turn.get('boundary_review_reasons') or [])
        if len(parts) > 1:
            proposals.append({'turn_index': index, 'lane': turn['lane'], 'source': turn['source'],
                              'segment_ids': turn['segment_ids'], 'kind': 'explicit_dialogue_marker',
                              'parts': parts, 'status': 'proposed_unverified',
                              'timing': 'unknown_within_parent_turn'})
        elif 'possible_short_exchange' in reasons:
            proposals.append({'turn_index': index, 'lane': turn['lane'], 'source': turn['source'],
                              'segment_ids': turn['segment_ids'], 'kind': 'possible_short_exchange',
                              'parts': [text], 'status': 'needs_segment_or_audio_evidence',
                              'timing': 'unknown_within_parent_turn'})
        lines.extend([f"## {turn['lane']} | {turn['start_seconds']:.2f}–{turn['end_seconds']:.2f}s | {turn['speaker']}", ''])
        if len(parts) > 1:
            lines.extend(['\n\n'.join(parts), '', '*Possible dialogue boundary; speaker and internal timing unverified.*', ''])
        else:
            lines.extend([text, ''])
        lines.append('Source segments: ' + ', '.join('`'+s+'`' for s in turn['segment_ids']))
        if turn.get('human_decisions'):
            lines.append('Human review: ' + ', '.join(turn['human_decisions']))
        lines.append('')
    report = {'schema_version': VERSION, 'projection_type': 'conversational_boundary_proposals',
              'session_id': data.get('session_id'), 'input_sha256': hashlib.sha256(canonical(data).encode()).hexdigest(),
              'turn_count': len(data['turns']), 'segment_count': len(ids), 'proposed_count': len(proposals),
              'proposals': proposals,
              'limitations': 'No per-segment timing in supplied input. No authoritative turn splitting, speaker attribution, or cross-track deduplication.'}
    return report, '\n'.join(lines)+'\n'

def export(source, output_dir):
    source, output_dir = Path(source).resolve(strict=True), Path(output_dir).absolute()
    if source.is_symlink() or not source.is_file():
        raise ValueError('Unsafe source')
    if output_dir == source.parent or output_dir in source.parents or source == output_dir or source in output_dir.parents:
        raise ValueError('Output cannot contain or replace source')
    if output_dir.is_symlink():
        raise ValueError('Unsafe output directory')
    data = json.loads(source.read_text(encoding='utf-8'))
    report, markdown = refine(data)
    if output_dir.exists():
        raise FileExistsError('Refusing existing output directory')
    output_dir.mkdir(parents=True, exist_ok=False)
    (output_dir/'boundary-proposals.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True)+'\n', encoding='utf-8')
    (output_dir/'transcript-conversational.md').write_text(markdown, encoding='utf-8')
    return {'output_dir': str(output_dir), 'proposed_count': report['proposed_count'], 'turn_count': report['turn_count'], 'segment_count': report['segment_count']}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source_json', type=Path)
    p.add_argument('--output-dir', required=True, type=Path)
    args = p.parse_args(argv)
    print(json.dumps(export(args.source_json, args.output_dir), indent=2, sort_keys=True))

if __name__ == '__main__':
    main()
