import copy
import json
import unittest

from processing.microphone_evidence import EvidenceThresholds, evaluate_microphone_evidence


class MicrophoneEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.measurements = dict(similarity=0.44, lag_seconds=0.02, application_rms=0.04,
                                 microphone_rms=0.005, peak_status="estimated")

    def evaluate(self, **changes):
        return evaluate_microphone_evidence({**self.measurements, **changes})

    def test_strong_similarity_candidate(self):
        self.assertEqual(self.evaluate()["classification"], "remote_leakage_candidate")

    def test_ambiguous_peak_preserved(self):
        result = self.evaluate(peak_status="unknown", peak_reason="ambiguous_peak")
        self.assertEqual(result["classification"], "remote_leakage_candidate")
        self.assertIn("ambiguous_peak_quality", result["reasons"])
        self.assertEqual(result["measurements"]["peak_reason"], "ambiguous_peak")

    def test_weak_correlation(self):
        self.assertEqual(self.evaluate(similarity=0.05)["classification"], "mixed_or_uncertain")

    def test_zero_microphone_energy(self):
        result = self.evaluate(microphone_rms=0)
        self.assertIn("insufficient_microphone_energy", result["reasons"])
        self.assertEqual(result["classification"], "mixed_or_uncertain")

    def test_zero_application_energy(self):
        self.assertEqual(self.evaluate(application_rms=0)["classification"], "mixed_or_uncertain")

    def test_missing_lag(self):
        self.assertIn("missing_lag", self.evaluate(lag_seconds=None)["reasons"])

    def test_out_of_range_lag(self):
        self.assertEqual(self.evaluate(lag_seconds=0.3)["classification"], "mixed_or_uncertain")

    def test_boundary_inclusive(self):
        self.assertEqual(self.evaluate(similarity=0.3, application_rms=0.001,
                                       microphone_rms=0.001, lag_seconds=-0.25)["classification"],
                         "remote_leakage_candidate")

    def test_invalid_numbers(self):
        for field, value in (("similarity", float("nan")), ("similarity", 1.1),
                             ("microphone_rms", -1), ("lag_seconds", float("inf")),
                             ("application_rms", True)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.evaluate(**{field: value})

    def test_invalid_peak_status(self):
        with self.assertRaises(ValueError):
            self.evaluate(peak_status="invalid")

    def test_invalid_structure(self):
        with self.assertRaises(ValueError):
            evaluate_microphone_evidence({})
        with self.assertRaises(ValueError):
            evaluate_microphone_evidence({**self.measurements, "extra": 1})

    def test_invalid_thresholds(self):
        for kwargs in (dict(strong_similarity=-0.1), dict(min_microphone_rms=0),
                       dict(max_absolute_lag_seconds=float("nan"))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                EvidenceThresholds(**kwargs)

    def test_threshold_override(self):
        result = evaluate_microphone_evidence(self.measurements, EvidenceThresholds(strong_similarity=0.5))
        self.assertEqual(result["classification"], "mixed_or_uncertain")

    def test_input_immutability_and_determinism(self):
        before = copy.deepcopy(self.measurements)
        first = self.evaluate(source_ref="sample-1")
        second = self.evaluate(source_ref="sample-1")
        self.assertEqual(self.measurements, before)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))

    def test_no_local_speech_inference(self):
        self.assertNotIn("local_speech", self.evaluate(similarity=0.01)["classification"])


if __name__ == "__main__":
    unittest.main()
