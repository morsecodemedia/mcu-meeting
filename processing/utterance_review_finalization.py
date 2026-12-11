"""Explicit source-verified finalization of human-review TUI exports."""
from __future__ import annotations
from pathlib import Path
from processing.assembly_discovery import _read_json
from processing.speaker_attribution_identity import canonical_bytes, digest_bytes
from processing.utterance_review_local_adapter import load_verified_review_session
from processing.utterance_review_service import set_review_decision, export_review_draft
from processing.utterance_review_identity import utterance_review_identity, utterance_review_fingerprint
from processing.utterance_review_publisher import publish_utterance_review
from processing.utterance_review_discovery import verify_utterance_review


def finalize_utterance_review(sessions_root, session_id, assembly_fingerprint, export, *, confirm=False):
    """Publish only after explicit confirmation; preserve undecided candidates."""
    if confirm is not True:
        raise ValueError('Explicit finalization confirmation required')
    if not isinstance(export, dict) or export.get('assembly_fingerprint') != assembly_fingerprint:
        raise ValueError('Invalid review export')
    loaded = load_verified_review_session(sessions_root, session_id, assembly_fingerprint,
        observations=export.get('observations'), candidate_ids=export.get('selected_candidate_ids'))
    manifest, segments, state = loaded['manifest'], loaded['segments'], loaded['state']
    if not isinstance(export.get('decisions'), list):
        raise ValueError('Invalid decision list')
    for d in export['decisions']:
        if not isinstance(d, dict) or 'candidate_id' not in d or 'decision' not in d:
            raise ValueError('Invalid review decision')
        state = set_review_decision(state, manifest, segments, d['candidate_id'], d['decision'])
    verified = export_review_draft(state, manifest, segments)
    if verified != export:
        raise ValueError('Export differs from validated reconstruction')
    session = Path(sessions_root).expanduser().resolve(strict=True) / session_id
    transcript_path = session / 'processing' / 'assembly' / assembly_fingerprint / 'transcript.json'
    if transcript_path.is_symlink():
        raise ValueError('Unsafe transcript')
    transcript = _read_json(transcript_path)
    raw_transcript = transcript_path.read_bytes()
    if transcript.get('segments') != segments:
        raise ValueError('Transcript changed after verification')
    identity = utterance_review_identity(session_id, assembly_fingerprint,
        digest_bytes(raw_transcript), digest_bytes(canonical_bytes(manifest) + b'\n'),
        digest_bytes(canonical_bytes(verified) + b'\n'))
    fp = utterance_review_fingerprint(identity)
    destination = session / 'processing' / 'utterance_review' / fp
    if destination.exists() or destination.is_symlink():
        result = verify_utterance_review(destination, fp, expected_identity=identity,
                                         transcript_path=transcript_path)
        return {**result, 'action': 'reused', 'path': str(destination)}
    try:
        published = publish_utterance_review(session, identity, verified)
    except FileExistsError:
        result = verify_utterance_review(destination, fp, expected_identity=identity,
                                         transcript_path=transcript_path)
        return {**result, 'action': 'reused', 'path': str(destination)}
    result = verify_utterance_review(Path(published['path']), fp,
                                     expected_identity=identity, transcript_path=transcript_path)
    return {**result, 'action': 'published', 'path': published['path']}
