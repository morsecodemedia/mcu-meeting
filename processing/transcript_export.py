"""Read-only, evidence-preserving transcript export from verified MCU publications."""
from __future__ import annotations

import argparse
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from processing.reconciliation_decision_planner import plan_verified_reconciliation
from processing.utterance_review_local_adapter import load_verified_review_session
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes


def _stamp(seconds):
    millis = round(seconds * 1000)
    hours, rem = divmod(millis, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f'{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}'


def build_transcript_export(segments, plan, *, session_id):
    """Build JSON-compatible export without modifying source objects.

    Review evidence is annotated only. No segments are removed or collapsed.
    """
    if not isinstance(segments, list) or not isinstance(plan, dict):
        raise ValueError('Invalid transcript export inputs')
    if not isinstance(session_id, str) or not session_id:
        raise ValueError('Invalid session ID')
    by_id = {}
    for s in segments:
        if not isinstance(s, dict) or not isinstance(s.get('id'), str) or not s['id'] or s['id'] in by_id:
            raise ValueError('Invalid or duplicate segment identity')
        if s.get('source') not in ('application_audio', 'microphone_audio'):
            raise ValueError('Unsupported transcript source')
        a, b = s.get('start_seconds'), s.get('end_seconds')
        if type(a) not in (int, float) or type(b) not in (int, float):
            raise ValueError('Invalid segment interval')
        import math
        if not math.isfinite(a) or not math.isfinite(b) or not 0 <= a < b:
            raise ValueError('Invalid segment interval')
        if not isinstance(s.get('text'), str):
            raise ValueError('Invalid segment text')
        by_id[s['id']] = s
    records = plan.get('records')
    if not isinstance(records, list) or len(records) != plan.get('candidate_count'):
        raise ValueError('Invalid reconciliation plan')
    candidate_ids = set()
    annotations = defaultdict(list)
    for r in records:
        cid = r.get('candidate_id')
        if not isinstance(cid, str) or cid in candidate_ids:
            raise ValueError('Invalid candidate identity')
        candidate_ids.add(cid)
        for key in ('application_segment_id', 'microphone_segment_id'):
            sid = r.get(key)
            if sid not in by_id:
                raise ValueError('Candidate references missing segment')
            annotations[sid].append({
                'candidate_id': cid,
                'human_decision': r.get('human_decision'),
                'disposition': r.get('disposition'),
                'independent_resolution_blocked': r.get('independent_resolution_blocked'),
            })
    if plan.get('candidate_count') != len(candidate_ids):
        raise ValueError('Candidate count mismatch')
    ordered = sorted(segments, key=lambda s: (s['start_seconds'], s['end_seconds'], s['source'], s['id']))
    out = []
    for s in ordered:
        # Copy only known fields; no inferred speaker identity.
        row = {k: s[k] for k in ('id', 'source', 'start_seconds', 'end_seconds', 'text')}
        row['speaker'] = s.get('speaker') if isinstance(s.get('speaker'), str) and s.get('speaker') else None
        row['candidate_evidence'] = sorted(annotations[s['id']], key=lambda a: a['candidate_id'])
        row['overlap_with_other_source'] = False
        out.append(row)
    # Sweep intervals across sources, avoiding quadratic comparisons.
    active = {'application_audio': [], 'microphone_audio': []}
    import heapq
    for row_index, row in enumerate(out):
        source = row['source']
        other = 'microphone_audio' if source == 'application_audio' else 'application_audio'
        while active[other] and active[other][0][0] <= row['start_seconds']:
            heapq.heappop(active[other])
        if active[other]:
            row['overlap_with_other_source'] = True
            for _, idx in active[other]:
                out[idx]['overlap_with_other_source'] = True
        heapq.heappush(active[source], (row['end_seconds'], row_index))
    return {
        'schema_version': 1, 'session_id': session_id,
        'assembly_fingerprint': plan['assembly_fingerprint'],
        'human_review_publication_fingerprint': plan['publication_fingerprint'],
        'source_transcript_sha256': plan['source_transcript_sha256'],
        'candidate_manifest_sha256': plan['candidate_manifest_sha256'],
        'human_review_sha256': plan['human_review_sha256'],
        'segment_count': len(out), 'candidate_count': len(records),
        'decision_count': plan['decision_count'],
        'disposition_counts': dict(plan['disposition_counts']),
        'segments': out,
        'limitations': ('Evidence-preserving chronological view, not a deduplicated transcript. '
                        'Human review decisions are annotations, not deletion or speaker-identity proof. '
                        'Cross-source timestamps may contain alignment uncertainty.'),
    }


def render_markdown(document):
    if not isinstance(document, dict) or not isinstance(document.get('segments'), list):
        raise ValueError('Invalid transcript document')
    lines = ['# MCU Meeting — Evidence-Preserving Transcript', '',
             f"Session: `{document['session_id']}`", '',
             f"Assembly: `{document['assembly_fingerprint']}`", '',
             f"Human review: `{document['human_review_publication_fingerprint']}`", '',
             f"Segments: {document['segment_count']} · Candidate relationships: {document['candidate_count']} · Explicit human decisions: {document['decision_count']}", '',
             '> This is a source-aware transcript, not a fully reconciled or deduplicated transcript. Both tracks are preserved.', '',
             '## Transcript', '']
    for s in document['segments']:
        speaker = f" · speaker: {s['speaker']}" if s['speaker'] else ''
        overlap = ' · cross-source overlap' if s['overlap_with_other_source'] else ''
        decisions = sorted({a['human_decision'] for a in s['candidate_evidence'] if a['human_decision']})
        review = f" · human review: {', '.join(decisions)}" if decisions else ''
        lines.append(f"**[{_stamp(s['start_seconds'])}–{_stamp(s['end_seconds'])}] {s['source']}{speaker}{overlap}{review}**")
        lines.append('')
        lines.append(s['text'] or '*[No recognized text]*')
        lines.append('')
        lines.append(f"<small>Segment ID: `{s['id']}`</small>")
        lines.append('')
    lines += ['## Evidence limitations', '', document['limitations'], '']
    return '\n'.join(lines)


def export_verified_transcript(sessions_root, session_id, assembly_fingerprint, review_fingerprint):
    plan = plan_verified_reconciliation(sessions_root, session_id, assembly_fingerprint, review_fingerprint)
    loaded = load_verified_review_session(sessions_root, session_id, assembly_fingerprint)
    doc = build_transcript_export(loaded['segments'], plan, session_id=session_id)
    if doc['segment_count'] != len(loaded['segments']):
        raise ValueError('Segment count changed')
    return doc, render_markdown(doc)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session_id')
    parser.add_argument('--sessions-root', type=Path, default=Path.home() / '.mcu-meeting/sessions')
    parser.add_argument('--assembly-fingerprint', required=True)
    parser.add_argument('--review-fingerprint', required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    doc, md = export_verified_transcript(args.sessions_root, args.session_id,
                                         args.assembly_fingerprint, args.review_fingerprint)
    root = args.sessions_root.expanduser().resolve(strict=True)
    output = args.output_dir.expanduser().absolute()
    if output == root or root in output.parents or output in root.parents:
        parser.error('Output directory must be separate from sessions root')
    if output.is_symlink() or not output.is_dir():
        parser.error('Output directory must already exist and not be a symlink')
    targets = [output / 'transcript.json', output / 'transcript.md']
    if any(p.exists() or p.is_symlink() for p in targets):
        parser.error('Refusing to overwrite an existing output')
    payloads = [canonical_bytes(doc) + b'\n', md.encode('utf-8')]
    written = []
    try:
        for path, content in zip(targets, payloads):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            written.append(path)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
    except BaseException:
        for path in written:
            path.unlink(missing_ok=True)
        raise
    print(json.dumps({'session_id': args.session_id, 'segment_count': doc['segment_count'],
                      'json': str(targets[0]), 'markdown': str(targets[1])}, sort_keys=True))


if __name__ == '__main__':
    main()
