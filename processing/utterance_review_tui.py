"""10F.7C.2B: Textual presentation adapter for the headless review service.

Launch with: python -m processing.utterance_review_tui --help
No network services; source artifacts are read-only.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from processing.reconciliation_semantic_review_discovery import verify_semantic_review
from processing.utterance_review_local_adapter import load_verified_review_session
from processing.utterance_review_playback import LocalPlayback
from processing.utterance_review_service import (
    export_review_draft, get_review_candidate, list_review_candidates, set_review_decision,
)


def load_review_inputs(sessions_root, session_id, assembly_fingerprint, *, semantic_fingerprint=None, observations_path=None):
    """Verify semantic publication if provided, then load source-verified assembly."""
    root = Path(sessions_root).expanduser().absolute()
    session = root / session_id
    selected = None
    if semantic_fingerprint is not None:
        directory = session / 'processing' / 'reconciliation_semantic_review' / semantic_fingerprint
        result = verify_semantic_review(directory, semantic_fingerprint)
        if result['classification'] != 'verified_complete':
            raise ValueError('Semantic review is not verified')
        # Only read after verifying publication. This is not source-bound semantic verification;
        # assembly verification happens independently in load_verified_review_session.
        review = json.loads((directory / 'review.json').read_text(encoding='utf-8'))
        if review['assembly_fingerprint'] != assembly_fingerprint:
            raise ValueError('Semantic review assembly mismatch')
        selected = sorted({r['candidate_id'] for r in review['records'] if r['review_priority'] == 1})
    observations = []
    if observations_path is not None:
        data = json.loads(Path(observations_path).read_text(encoding='utf-8'))
        if data.get('session_id') != session_id or not isinstance(data.get('observations'), list):
            raise ValueError('Observation session mismatch')
        observations = [{'interval_seconds': x['interval_seconds'], 'finding': x['finding']}
                        for x in data['observations']]
    loaded = load_verified_review_session(root, session_id, assembly_fingerprint,
                                          observations=observations, candidate_ids=selected)
    return loaded


def export_exclusive(path, export):
    """Create a new user-selected draft file, never overwrite or follow symlinks."""
    target = Path(path).expanduser().absolute()
    payload = (json.dumps(export, sort_keys=True, ensure_ascii=False, indent=2,
                          allow_nan=False) + '\n').encode('utf-8')
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return target


def run_tui(loaded, session_dir, export_path):
    try:
        from textual.app import App, ComposeResult
        from textual.containers import Horizontal, Vertical
        from textual.widgets import Footer, Header, Static
    except ImportError as exc:
        raise RuntimeError('Textual is required: .venv/bin/python -m pip install textual') from exc

    class ReviewApp(App):
        TITLE = 'MCU Meeting / Utterance Review'
        CSS = '''
        Screen { layout: vertical; }
        #summary { height: 4; padding: 1 2; border: round $accent; }
        #transcripts { height: 1fr; }
        #transcripts > Static { width: 1fr; padding: 1 2; border: round $secondary; overflow-y: auto; }
        #observations { height: 7; padding: 1 2; border: round $secondary; overflow-y: auto; }
        #status { height: 3; padding: 1 2; }
        '''
        BINDINGS = [
            ('n', 'next_candidate', 'Next'), ('p', 'previous_candidate', 'Previous'),
            ('a', 'play_app', 'App audio'), ('m', 'play_mic', 'Mic audio'),
            ('x', 'stop_audio', 'Stop'), ('s', 'same', 'Same'),
            ('d', 'distinct', 'Distinct'), ('u', 'uncertain', 'Clear'),
            ('e', 'export', 'Export'), ('q', 'quit', 'Quit'),
        ]

        def __init__(self):
            super().__init__()
            self.manifest = loaded['manifest']
            self.segments = loaded['segments']
            self.state = loaded['state']
            self.ids = list(self.state['selected_candidate_ids'])
            self.index = 0
            self.player = LocalPlayback()

        def compose(self) -> ComposeResult:
            yield Header()
            yield Static(id='summary')
            with Horizontal(id='transcripts'):
                yield Static(id='application')
                yield Static(id='microphone')
            yield Static(id='observations')
            yield Static('n/p navigate | a/m play | x stop | s/d/u decide | e export | q quit', id='status')
            yield Footer()

        def on_mount(self):
            self.refresh_candidate()

        def on_unmount(self):
            self.player.close()

        def refresh_candidate(self):
            if not self.ids:
                self.query_one('#summary', Static).update('No candidates in selected scope')
                return
            cid = self.ids[self.index]
            detail = get_review_candidate(self.state, self.manifest, self.segments, cid)
            candidate = detail['candidate']
            request = candidate['review_request']
            self.query_one('#summary', Static).update(
                f'Candidate {self.index + 1}/{len(self.ids)} | {cid[:16]} | '
                f'{request["overlap_start_us"] / 1e6:.2f}-{request["overlap_end_us"] / 1e6:.2f}s\n'
                f'{candidate["original_classification"]} | '
                f'{candidate["correspondence"]["classification"]}')
            self.query_one('#application', Static).update('APPLICATION AUDIO\n\n' + detail['application_segment']['text'])
            self.query_one('#microphone', Static).update('MICROPHONE AUDIO\n\n' + detail['microphone_segment']['text'])
            observations = detail['observations']
            self.query_one('#observations', Static).update('LISTENING OBSERVATIONS\n' +
                ('\n'.join(str(o['interval_seconds']) + ': ' + o['finding'] for o in observations)
                 if observations else '(none)'))

        def action_next_candidate(self):
            if self.ids:
                self.index = (self.index + 1) % len(self.ids)
                self.refresh_candidate()

        def action_previous_candidate(self):
            if self.ids:
                self.index = (self.index - 1) % len(self.ids)
                self.refresh_candidate()

        def _decide(self, decision):
            if not self.ids:
                return
            cid = self.ids[self.index]
            self.state = set_review_decision(self.state, self.manifest, self.segments, cid, decision)
            self.refresh_candidate()
            self.notify('Draft updated in memory; export to save')

        def action_same(self): self._decide('same_spoken_event')
        def action_distinct(self): self._decide('distinct_spoken_events')
        def action_uncertain(self): self._decide(None)

        def _play(self, track):
            if not self.ids:
                return
            detail = get_review_candidate(self.state, self.manifest, self.segments, self.ids[self.index])
            request = detail['candidate']['review_request']
            start = max(0, request['overlap_start_us'] / 1e6 - 2)
            end = request['overlap_end_us'] / 1e6 + 2
            end = min(end, start + 30)
            try:
                self.player.play(session_dir, track, start, end)
                self.notify(f'Playing {track} {start:.1f}-{end:.1f}s')
            except (OSError, ValueError, RuntimeError) as exc:
                self.notify(str(exc), severity='error')

        def action_play_app(self): self._play('application')
        def action_play_mic(self): self._play('microphone')
        def action_stop_audio(self): self.player.stop()

        def action_export(self):
            try:
                draft = export_review_draft(self.state, self.manifest, self.segments)
                export_exclusive(export_path, draft)
                self.notify(f'Exported {export_path}')
            except (OSError, ValueError) as exc:
                self.notify(f'Export failed: {exc}', severity='error')

    ReviewApp().run()


def main(argv=None):
    parser = argparse.ArgumentParser(description='Local MCU utterance review TUI')
    parser.add_argument('session_id')
    parser.add_argument('assembly_fingerprint')
    parser.add_argument('--sessions-root', default=str(Path.home() / '.mcu-meeting/sessions'))
    parser.add_argument('--semantic-fingerprint', help='Scope to verified Priority 1 semantic candidates')
    parser.add_argument('--observations', help='Local interval-level observations JSON')
    parser.add_argument('--export', required=True, help='New output JSON path (never overwritten)')
    args = parser.parse_args(argv)
    loaded = load_review_inputs(args.sessions_root, args.session_id, args.assembly_fingerprint,
                                semantic_fingerprint=args.semantic_fingerprint,
                                observations_path=args.observations)
    run_tui(loaded, Path(args.sessions_root).expanduser() / args.session_id, args.export)


if __name__ == '__main__':
    main()
