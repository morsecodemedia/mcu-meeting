import json
import tempfile
import unittest
from pathlib import Path
from processing.readable_transcript import project, render, export


def segment(sid, source, a, b, text='spoken'):
    return dict(id=sid, source=source, start_seconds=a, end_seconds=b, text=text,
                speaker='unresolved', candidate_evidence=[])


def fixture():
    segs = [segment('a1','application_audio',0,2), segment('m1','microphone_audio',1,3),
            segment('m2','microphone_audio',3,4)]
    return dict(session_id='s', assembly_fingerprint='a', human_review_publication_fingerprint='r',
                segment_count=len(segs), segments=segs)


class ProjectionTests(unittest.TestCase):
    def test_two_lanes_preserve_every_segment(self):
        p = project(fixture())
        self.assertEqual(p['primary_segment_ids'], ['a1','m2'])
        self.assertEqual(p['companion_segment_ids'], ['m1'])
    def test_determinism(self):
        d = fixture()
        self.assertEqual(project(d), project(d))
        self.assertEqual(render(d, project(d)), render(d, project(d)))
    def test_review_annotation(self):
        d = fixture()
        d['segments'][0]['candidate_evidence'] = [dict(human_decision='distinct_spoken_events')]
        self.assertIn('distinct_spoken_events', render(d, project(d)))
    def test_reject_duplicate_ids(self):
        d = fixture(); d['segments'][1]['id'] = 'a1'
        with self.assertRaises(ValueError): project(d)
    def test_reject_bad_interval(self):
        d = fixture(); d['segments'][0]['end_seconds'] = 0
        with self.assertRaises(ValueError): project(d)
    def test_exclusive_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); source = root/'source.json'; out = root/'out'; out.mkdir()
            source.write_text(json.dumps(fixture()))
            result = export(source, out)
            self.assertEqual(result['source_segment_count'], 3)
            self.assertTrue((out/'transcript-readable.md').is_file())
            with self.assertRaises(FileExistsError): export(source, out)
    def test_source_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td); source = root/'source.json'; out = root/'out'; out.mkdir()
            source.write_text(json.dumps(fixture()))
            before = source.read_bytes(); export(source, out)
            self.assertEqual(source.read_bytes(), before)


if __name__ == '__main__': unittest.main()
