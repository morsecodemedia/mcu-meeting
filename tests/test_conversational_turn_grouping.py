import unittest
from processing.conversational_turn_grouping import group_lane, speaker_label


def seg(i, start, end, text='hello', speaker='unresolved', decisions=()):
    return {'id': f'application_audio:0:{i}', 'source': 'application_audio', 'speaker': speaker,
            'start_seconds': start, 'end_seconds': end, 'text': text,
            'candidate_evidence': [{'human_decision': d} for d in decisions]}


class TurnGroupingTests(unittest.TestCase):
    def test_adjacent(self):
        x = group_lane([seg(0, 0, 1), seg(1, 1, 2)], 'primary')
        self.assertEqual(len(x), 1)
        self.assertEqual(len(x[0]['segment_ids']), 2)

    def test_pause(self):
        self.assertEqual(len(group_lane([seg(0, 0, 1), seg(1, 4, 5)], 'primary')), 2)

    def test_speaker_change(self):
        self.assertEqual(len(group_lane([seg(0, 0, 1, speaker='SPEAKER_00'), seg(1, 1, 2, speaker='SPEAKER_01')], 'primary')), 2)

    def test_unknown_not_invented(self):
        self.assertEqual(speaker_label('unresolved'), 'SPEAKER_UNKNOWN')
        self.assertEqual(speaker_label('Alice'), 'SPEAKER_UNKNOWN')

    def test_distinct_boundary(self):
        self.assertEqual(len(group_lane([seg(0, 0, 1), seg(1, 1, 2, decisions=('distinct_spoken_events',))], 'primary')), 2)

    def test_dialogue_dash_boundary(self):
        self.assertEqual(len(group_lane([seg(0, 0, 1), seg(1, 1, 2, text='- Yes')], 'primary')), 2)

    def test_max_turn(self):
        self.assertEqual(len(group_lane([seg(0, 0, 20), seg(1, 20, 35)], 'primary')), 2)


if __name__ == '__main__':
    unittest.main()
