import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from processing.teams_delay_diagnostic import estimate_pair, characterize, resample

class DelayTests(unittest.TestCase):
    @staticmethod
    def signal(seed=4, n=16000):
        rng=np.random.default_rng(seed)
        return rng.normal(0,.2,n)

    def test_known_positive_delay(self):
        x=self.signal()
        d=48
        y=np.r_[np.zeros(d),x[:-d]]
        r=estimate_pair(x,y)
        self.assertEqual(r['status'],'agreement_candidate')
        self.assertAlmostEqual(r['ncc']['lag_ms'],6,delta=.125)
        self.assertAlmostEqual(r['gcc_phat']['lag_ms'],6,delta=.125)

    def test_negative_delay(self):
        x=self.signal()
        y=np.r_[x[24:],np.zeros(24)]
        r=estimate_pair(x,y)
        self.assertAlmostEqual(r['gcc_phat']['lag_ms'],-3,delta=.125)

    def test_polarity_inversion(self):
        x=self.signal()
        y=-np.r_[np.zeros(40),x[:-40]]
        r=estimate_pair(x,y)
        self.assertEqual(r['ncc']['polarity'],'negative')
        self.assertAlmostEqual(r['gcc_phat']['lag_ms'],5,delta=.125)

    def test_reflections(self):
        x=self.signal()
        y=np.r_[np.zeros(40),x[:-40]] + .25*np.r_[np.zeros(90),x[:-90]]
        r=estimate_pair(x,y)
        self.assertAlmostEqual(r['gcc_phat']['lag_ms'],5,delta=.25)

    def test_noise(self):
        x=self.signal()
        rng=np.random.default_rng(9)
        y=np.r_[np.zeros(32),x[:-32]] + rng.normal(0,.04,len(x))
        r=estimate_pair(x,y)
        self.assertAlmostEqual(r['gcc_phat']['lag_ms'],4,delta=.25)

    def test_silence(self):
        r=estimate_pair(np.zeros(16000),self.signal())
        self.assertEqual(r['status'],'insufficient_signal')

    def test_ambiguous_periodic(self):
        t=np.arange(16000)/8000
        x=np.sin(2*np.pi*400*t)
        y=np.roll(x,32)
        r=estimate_pair(x,y)
        self.assertEqual(r['status'],'ambiguous_or_disagreeing')

    def test_invalid(self):
        with self.assertRaises(ValueError):
            estimate_pair(np.ones(100),np.ones(99))

    def test_polyphase_resample(self):
        x=np.sin(2*np.pi*200*np.arange(48000)/48000)
        y=resample(x,48000)
        self.assertEqual(len(y),8000)
        self.assertLess(abs(np.std(y)-np.std(x)),.005)

if __name__=='__main__':unittest.main()
