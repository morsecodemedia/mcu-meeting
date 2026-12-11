import unittest
import numpy as np
from processing.acoustic_echo_explainability import estimate_window

class EchoTests(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(42)
        self.a = rng.normal(0, .08, 16000)
        self.m = np.zeros_like(self.a)
        self.m[104:] = .7*self.a[:-104]

    def test_leakage(self):
        r=estimate_window(self.a,self.m)
        self.assertEqual(r['classification'],'likely_remote_leakage')
        self.assertGreater(r['heldout_r2'],.9)

    def test_local_independent(self):
        rng=np.random.default_rng(7)
        r=estimate_window(self.a,rng.normal(0,.08,len(self.a)))
        self.assertEqual(r['classification'],'uncertain')

    def test_overlap_not_claimed_local(self):
        rng=np.random.default_rng(8)
        r=estimate_window(self.a,self.m+rng.normal(0,.06,len(self.a)))
        self.assertIn(r['classification'],('uncertain','likely_remote_leakage'))

    def test_silence(self):
        r=estimate_window(np.zeros_like(self.a),np.zeros_like(self.a))
        self.assertEqual(r['classification'],'uncertain')

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            estimate_window(self.a,self.m[:-1])

    def test_nonfinite(self):
        a=self.a.copy();a[1]=np.nan
        with self.assertRaises(ValueError):
            estimate_window(a,self.m)

    def test_determinism(self):
        self.assertEqual(estimate_window(self.a,self.m),estimate_window(self.a,self.m))

    def test_negative_delay(self):
        m=np.zeros_like(self.a);m[:-104]=.7*self.a[104:]
        self.assertLess(estimate_window(self.a,m)['lag_ms'],0)

if __name__=='__main__':
    unittest.main()
