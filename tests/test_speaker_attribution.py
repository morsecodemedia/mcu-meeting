"""Synthetic acceptance tests for source-aware speaker attribution."""
import copy
import json
import math
import unittest

from processing.speaker_attribution import (
    AttributionThresholds, attribute_segments, union_duration,
)


def seg(id="a", start=0, end=4, source="application_audio"):
    return {"id": id, "start_seconds": start, "end_seconds": end, "source": source}


def turn(speaker="A", start=0, end=4, source="application_audio"):
    return {"speaker": speaker, "start_seconds": start, "end_seconds": end, "source": source}


def evaluate(segments=None, turns=None, reviewed=("A", "B"), mixed=("X",), thresholds=None):
    return attribute_segments({"segments": [seg()] if segments is None else segments},
                              {"speaker_turns": [turn()] if turns is None else turns},
                              reviewed, mixed, thresholds)


class SpeakerAttributionTests(unittest.TestCase):
    def one(self, **kwargs):
        return evaluate(**kwargs)["attributions"][0]

    def test_single_speaker_candidate(self):
        result = self.one()
        self.assertEqual((result["status"], result["speaker"]), ("candidate", "A"))
        self.assertEqual(result["coverage"], 1)

    def test_same_speaker_union_not_double_counted(self):
        result = self.one(turns=[turn(end=3), turn(start=2)])
        self.assertEqual(result["speaker_evidence_seconds"]["A"], 4)
        self.assertEqual(result["simultaneous_speech_seconds"], 0)

    def test_union_duration(self):
        self.assertEqual(union_duration([(0, 2), (1, 3), (4, 5)]), 4)

    def test_competition_and_simultaneous_speech(self):
        result = self.one(turns=[turn("A", 0, 4), turn("B", 1, 3)])
        self.assertEqual(result["simultaneous_speech_seconds"], 2)
        self.assertEqual(result["competing_speaker_seconds"], 2)
        self.assertEqual(result["status"], "ambiguous")

    def test_mixed_overlap_is_measured(self):
        result = self.one(turns=[turn(), turn("X", 1, 1.25)])
        self.assertEqual(result["mixed_overlap_seconds"], 0.25)
        self.assertEqual(result["reasons"], ["mixed_cluster_overlap"])
        accepted = self.one(turns=[turn(), turn("X", 1, 1.25)],
                            thresholds=AttributionThresholds(max_mixed_overlap_seconds=0.25))
        self.assertEqual(accepted["status"], "candidate")

    def test_mixed_union_not_double_counted(self):
        result = self.one(turns=[turn(), turn("X", 1, 2), turn("Y", 1.5, 2.5)],
                          mixed=("X", "Y"))
        self.assertEqual(result["mixed_overlap_seconds"], 1.5)

    def test_missing_source_stays_unresolved(self):
        result = self.one(segments=[seg(source="microphone_audio")])
        self.assertEqual(result["status"], "unresolved")
        self.assertEqual(result["reasons"], ["no_source_diarization"])

    def test_source_isolation(self):
        result = self.one(turns=[turn("A", 0, 4, "microphone_audio")])
        self.assertEqual(result["status"], "unresolved")

    def test_insufficient_coverage(self):
        result = self.one(turns=[turn(end=1)])
        self.assertEqual(result["status"], "ambiguous")
        self.assertIn("insufficient_coverage", result["reasons"])

    def test_competing_speaker_ambiguity(self):
        result = self.one(turns=[turn("A", 0, 3), turn("B", 2, 4)])
        self.assertIn("competing_speaker_evidence", result["reasons"])

    def test_no_reviewed_evidence(self):
        result = self.one(turns=[turn("X")])
        self.assertEqual(result["status"], "unresolved")

    def test_invalid_segment_intervals(self):
        for start, end in [(1, 1), (2, 1), (-1, 2), (float("nan"), 2), (0, float("inf")), (True, 2)]:
            with self.subTest(start=start, end=end):
                self.assertEqual(self.one(segments=[seg(start=start, end=end)])["status"], "invalid")

    def test_invalid_turn_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(turns=[turn(end=float("nan"))])

    def test_duplicate_segment_ids_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(segments=[seg(), seg()])

    def test_overlapping_review_groups_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(reviewed=("A", "X"))

    def test_invalid_thresholds(self):
        for value in [-1, 1.01, float("nan"), True]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                AttributionThresholds(min_coverage=value)

    def test_determinism_and_immutability(self):
        transcript = {"segments": [seg("b", 1, 4), seg("a", 0, 3)]}
        diarization = {"speaker_turns": [turn("B", 1, 4), turn("A", 0, 3)]}
        before = copy.deepcopy((transcript, diarization))
        first = attribute_segments(transcript, diarization, ["B", "A"], ["X"])
        second = attribute_segments(transcript, diarization, ["A", "B"], ["X"])
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))
        self.assertEqual((transcript, diarization), before)
        self.assertEqual([r["segment_id"] for r in first["attributions"]], ["b", "a"])

    def test_half_open_intervals_do_not_overlap_at_boundary(self):
        result = self.one(turns=[turn("A", 0, 2), turn("B", 2, 4)])
        self.assertEqual(result["simultaneous_speech_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
