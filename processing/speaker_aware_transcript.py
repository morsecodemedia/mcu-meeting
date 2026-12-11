"""Evidence-bound, read-only speaker-aware two-lane transcript projection."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path
from processing.readable_transcript import project, canonical, stamp
from processing.speaker_attribution_discovery import verify_attribution

SPEAKER = re.compile(r'^SPEAKER_[0-9]{2,}$')


def build(source, attribution, *, attribution_fingerprint, evidence_level):
    lanes = project(source)
    rows = attribution.get('attributions')
    if not isinstance(rows, list):
        raise ValueError('Missing attribution records')
    indexed = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('segment_id'), str) or row['segment_id'] in indexed:
            raise ValueError('Invalid or duplicate attribution record')
        indexed[row['segment_id']] = row
    segments = {s['id']: s for s in source['segments']}
    if set(indexed) != set(segments):
        raise ValueError('Attribution and transcript segment sets differ')
    output = []
    counts = Counter()
    for lane, ids in (('primary', lanes['primary_segment_ids']), ('companion', lanes['companion_segment_ids'])):
        for sid in ids:
            original, attr = segments[sid], indexed[sid]
            if (attr.get('source') != original['source'] or
                attr.get('start_seconds') != original['start_seconds'] or
                attr.get('end_seconds') != original['end_seconds']):
                raise ValueError('Attribution segment metadata mismatch')
            status = attr.get('status')
            if status not in ('candidate', 'ambiguous', 'unresolved'):
                raise ValueError('Unknown attribution status')
            label = attr.get('speaker')
            if status == 'candidate':
                if not isinstance(label, str) or not SPEAKER.fullmatch(label):
                    raise ValueError('Candidate lacks valid speaker ID')
                display = label
            else:
                if label is not None:
                    raise ValueError('Noncandidate attribution has speaker label')
                display = 'SPEAKER_UNKNOWN'
            counts[status] += 1
            output.append({**original, 'lane': lane, 'speaker': display,
                           'attribution_status': status,
                           'attribution_evidence_level': evidence_level,
                           'speaker_provisional': status == 'candidate',
                           'attribution_reasons': attr.get('reasons', [])})
    if len(output) != len(segments):
        raise ValueError('Segment conservation failed')
    turns = []
    for row in output:
        prev = turns[-1] if turns else None
        decisions = sorted({e['human_decision'] for e in row['candidate_evidence']
                            if isinstance(e, dict) and isinstance(e.get('human_decision'), str)})
        leading_dialogue = bool(re.match(r'^\s*[-\u2014]\s+', row['text']))
        join = (prev is not None and prev['lane'] == row['lane'] and
                prev['speaker'] == row['speaker'] and
                prev['attribution_status'] == row['attribution_status'] and
                prev['source'] == row['source'] and
                0 <= row['start_seconds'] - prev['end_seconds'] <= 1.5 and
                row['end_seconds'] - prev['start_seconds'] <= 30 and
                not leading_dialogue and not prev['_distinct'] and
                'distinct_spoken_events' not in decisions)
        if join:
            prev['end_seconds'] = row['end_seconds']
            prev['segment_ids'].append(row['id'])
            prev['texts'].append(row['text'])
            prev['human_decisions'] = sorted(set(prev['human_decisions']) | set(decisions))
            prev['overlap_with_other_source'] |= bool(row.get('overlap_with_other_source'))
        else:
            turns.append({'lane': row['lane'], 'source': row['source'], 'speaker': row['speaker'],
                          'speaker_provisional': row['speaker_provisional'],
                          'attribution_status': row['attribution_status'],
                          'start_seconds': row['start_seconds'], 'end_seconds': row['end_seconds'],
                          'segment_ids': [row['id']], 'texts': [row['text']],
                          'human_decisions': decisions,
                          'overlap_with_other_source': bool(row.get('overlap_with_other_source')),
                          '_distinct': 'distinct_spoken_events' in decisions})
    for turn in turns:
        turn.pop('_distinct')
        turn['text'] = ' '.join(s.strip() for s in turn.pop('texts') if s.strip())
    return {'schema_version': 1, 'projection_type': 'speaker_aware_two_lane',
            'session_id': source['session_id'], 'assembly_fingerprint': source['assembly_fingerprint'],
            'human_review_publication_fingerprint': source['human_review_publication_fingerprint'],
            'attribution_fingerprint': attribution_fingerprint, 'attribution_evidence_level': evidence_level,
            'segment_count': len(output), 'status_counts': dict(sorted(counts.items())),
            'segments': output, 'turns': turns,
            'limitations': 'Candidate speaker labels are provisional, not verified identities. Unknown speech remains unknown. Two lanes retain overlapping source evidence; no deduplication or transcription correction.'}


def render(document):
    lines = ['# MCU Meeting - Speaker-Aware Transcript', '',
             '> Provisional speaker labels; this is not a deduplicated transcript.', '',
             f"Session: `{document['session_id']}`", '',
             f"Attribution: `{document['attribution_fingerprint']}` ({document['attribution_evidence_level']})", '',
             f"Segments: {document['segment_count']} | Turns: {len(document['turns'])}", '']
    for lane, heading in [('primary', 'Primary reading lane'), ('companion', 'Companion microphone evidence')]:
        lines.extend(['## ' + heading, ''])
        if lane == 'companion':
            lines.extend(['> Overlapping microphone speech is retained, not discarded.', ''])
        for turn in document['turns']:
            if turn['lane'] != lane:
                continue
            label = turn['speaker'] + (' (provisional)' if turn['speaker_provisional'] else '')
            lines.extend([f"### {stamp(turn['start_seconds'])}-{stamp(turn['end_seconds'])} | {label}", '',
                          turn['text'] or '*[empty transcription]*', '',
                          'Segments: ' + ', '.join('`'+i+'`' for i in turn['segment_ids']),
                          'Human review: ' + (', '.join(turn['human_decisions']) if turn['human_decisions'] else 'none'), ''])
    lines.extend(['## Limitations', '', document['limitations'], ''])
    return '\n'.join(lines)


def export(source_json, attribution_dir, assembly_transcript, output_dir):
    source_path = Path(source_json).expanduser().resolve(strict=True)
    original_path = Path(assembly_transcript).expanduser().resolve(strict=True)
    pub = Path(attribution_dir).expanduser().absolute()
    dest = Path(output_dir).expanduser().absolute()
    if any(p.is_symlink() for p in (source_path, original_path, pub, dest)):
        raise ValueError('Symlink input/output refused')
    if not dest.is_dir() or any(dest == p.parent or dest in p.parents or p == dest for p in (source_path, original_path, pub)):
        raise ValueError('Output must be an existing separate directory')
    names = ('transcript-speaker-aware.md', 'transcript-speaker-aware.json')
    if any((dest / n).exists() or (dest / n).is_symlink() for n in names):
        raise FileExistsError('Refusing existing outputs')
    fp = pub.name
    result = verify_attribution(pub, fp)
    if result['classification'] != 'verified_complete':
        raise ValueError('Unverified attribution')
    provenance = json.loads((pub / 'provenance.json').read_bytes())
    identity = provenance['identity']
    source = json.loads(source_path.read_bytes())
    if source['session_id'] != identity['session_id'] or source['assembly_fingerprint'] != identity['assembly_fingerprint']:
        raise ValueError('Publication/source identity mismatch')
    raw_assembly = original_path.read_bytes()
    if hashlib.sha256(raw_assembly).hexdigest() != identity['transcript_sha256']:
        raise ValueError('Assembly transcript hash mismatch')
    original = json.loads(raw_assembly)
    if {s['id'] for s in original['segments']} != {s['id'] for s in source['segments']}:
        raise ValueError('Assembly segment set mismatch')
    for s in original['segments']:
        e = next(x for x in source['segments'] if x['id'] == s['id'])
        if any(s[k] != e[k] for k in ('source', 'start_seconds', 'end_seconds', 'text')):
            raise ValueError('Assembly transcript content mismatch')
    attribution = json.loads((pub / 'attribution.json').read_bytes())
    document = build(source, attribution, attribution_fingerprint=fp, evidence_level=identity['evidence_level'])
    document['source_export_sha256'] = hashlib.sha256(source_path.read_bytes()).hexdigest()
    document['assembly_transcript_sha256'] = identity['transcript_sha256']
    created = []
    try:
        for name, content in ((names[0], render(document).encode('utf-8')),
                              (names[1], canonical(document))):
            p = dest / name
            fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            created.append(p)
            with os.fdopen(fd, 'wb') as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
    except BaseException:
        for p in created:
            p.unlink(missing_ok=True)
        raise
    return {'output_dir': str(dest), 'segment_count': document['segment_count'],
            'turn_count': len(document['turns']), 'status_counts': document['status_counts']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source_json', type=Path)
    parser.add_argument('--attribution-dir', required=True, type=Path)
    parser.add_argument('--assembly-transcript', required=True, type=Path)
    parser.add_argument('--output-dir', required=True, type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(export(args.source_json, args.attribution_dir, args.assembly_transcript, args.output_dir), indent=2))


if __name__ == '__main__':
    main()
