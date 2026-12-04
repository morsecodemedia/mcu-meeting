"""Synthetic contract tests for the bounded measurement adapter."""
import unittest
from unittest.mock import patch
import numpy as np

from processing.microphone_measurements import measure_microphone_window


class MicrophoneMeasurementsTests(unittest.TestCase):
    def setUp(self):
        self.app = np.array([0., 0.1, -0.1, 0.2, -0.2] * 200)
        self.mic = self.app.copy()

    def run_with(self, offset, peak):
        with patch('processing.microphone_measurements.estimate_offset', return_value=offset), \
             patch('processing.microphone_measurements.peak_quality', return_value=peak):
            return measure_microphone_window(self.app, self.mic, 1000)

    def test_clear_peak_candidate(self):
        result = self.run_with({'status':'estimated','offset_seconds':0.01,'similarity':0.8},
                               {'status':'estimated','lag_seconds':0.01,'similarity':0.8})
        self.assertEqual(result['evaluation']['classification'], 'remote_leakage_candidate')
        self.assertEqual(result['measurements']['lag_seconds'], 0.01)

    def test_ambiguous_peak_forces_uncertain(self):
        result = self.run_with({'status':'estimated','offset_seconds':0.01,'similarity':0.8},
                               {'status':'unknown','reason':'ambiguous_peak','lag_seconds':0.01,'similarity':0.8})
        self.assertIsNone(result['measurements']['lag_seconds'])
        self.assertEqual(result['measurements']['peak_reason'], 'ambiguous_peak')
        self.assertEqual(result['evaluation']['classification'], 'mixed_or_uncertain')

    def test_weak_offset_has_no_lag(self):
        result = self.run_with({'status':'unknown','reason':'weak_correlation','similarity':0.08},
                               {'status':'unknown','reason':'weak_correlation','similarity':0.08})
        self.assertEqual(result['measurements']['similarity'], 0.08)
        self.assertIsNone(result['measurements']['lag_seconds'])

    def test_inconsistent_estimates(self):
        result = self.run_with({'status':'estimated','offset_seconds':0.01,'similarity':0.8},
                               {'status':'estimated','lag_seconds':0.04,'similarity':0.8})
        self.assertIsNone(result['measurements']['lag_seconds'])
        self.assertEqual(result['measurements']['peak_reason'], 'inconsistent_lag_estimates')

    def test_rms_uses_original_samples(self):
        result = self.run_with({'status':'unknown','reason':'insufficient_signal'},
                               {'status':'unknown','reason':'insufficient_signal'})
        self.assertAlmostEqual(result['measurements']['application_rms'], float(np.sqrt(np.mean(self.app**2))))

    def test_zero_energy_uncertain(self):
        with patch('processing.microphone_measurements.estimate_offset', return_value={'status':'unknown','reason':'insufficient_signal'}), \
             patch('processing.microphone_measurements.peak_quality', return_value={'status':'unknown','reason':'insufficient_signal'}):
            result = measure_microphone_window(np.zeros(1000), np.zeros(1000), 1000)
        self.assertEqual(result['evaluation']['classification'], 'mixed_or_uncertain')

    def test_invalid_samples(self):
        for bad in ([[1,2],[3,4]], [1,float('nan')], [1,float('inf')], ['a','b']):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                measure_microphone_window(bad, bad, 1000)

    def test_invalid_rate(self):
        for rate in (0, -1, float('nan'), True, 200000):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                measure_microphone_window(self.app, self.mic, rate)

    def test_invalid_lag_range(self):
        for lag in (0, -0.1, 0.3, float('inf')):
            with self.subTest(lag=lag), self.assertRaises(ValueError):
                measure_microphone_window(self.app, self.mic, 1000, max_lag_seconds=lag)

    def test_mismatched_lengths(self):
        with self.assertRaises(ValueError):
            measure_microphone_window(self.app, self.mic[:-1], 1000)

    def test_oversized_window(self):
        with self.assertRaises(ValueError):
            measure_microphone_window(np.zeros(12001), np.zeros(12001), 1000)

    def test_input_immutability_and_determinism(self):
        before = self.app.copy()
        a = self.run_with({'status':'estimated','offset_seconds':0.0,'similarity':0.9},
                          {'status':'estimated','lag_seconds':0.0,'similarity':0.9})
        b = self.run_with({'status':'estimated','offset_seconds':0.0,'similarity':0.9},
                          {'status':'estimated','lag_seconds':0.0,'similarity':0.9})
        self.assertEqual(a,b)
        np.testing.assert_array_equal(before, self.app)


if __name__ == '__main__':
    unittest.main()
