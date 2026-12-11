import math
import tempfile
import unittest
import wave
from pathlib import Path
import numpy as np
from processing.acoustic_source_evidence import estimate_window, analyze

RATE=8000

def tone(t):
    return .15*np.sin(2*np.pi*310*t)+.09*np.sin(2*np.pi*730*t)+.05*np.sin(2*np.pi*1130*t)

class AcousticTests(unittest.TestCase):
    def test_leakage(self):
        t=np.arange(16000)/RATE
        rng=np.random.default_rng(12)
        a=np.convolve(rng.normal(0,.1,len(t)), np.ones(9)/9, mode="same")
        m=np.r_[np.zeros(32),a[:-32]]*.7
        r=estimate_window(a,m)
        self.assertEqual(r['classification'],'likely_remote_leakage')
        self.assertAlmostEqual(r['lag_ms'],4.,delta=.125)
    def test_independent_speech_is_not_claimed(self):
        rng=np.random.default_rng(1)
        t=np.arange(16000)/RATE
        r=estimate_window(tone(t),rng.normal(0,.1,len(t)))
        self.assertEqual(r['classification'],'uncertain')
    def test_overlap_conservative(self):
        rng=np.random.default_rng(2)
        t=np.arange(16000)/RATE
        r=estimate_window(tone(t),tone(t)*.5+rng.normal(0,.12,len(t)))
        self.assertIn(r['classification'],('likely_remote_leakage','uncertain'))
    def test_silence(self):
        self.assertEqual(estimate_window(np.zeros(16000),np.zeros(16000))['classification'],'uncertain')
    def test_mic_only_not_proven_local(self):
        t=np.arange(16000)/RATE
        self.assertEqual(estimate_window(np.zeros(16000),tone(t))['classification'],'uncertain')
    def test_bad_signal(self):
        with self.assertRaises(ValueError):
            estimate_window(np.zeros(100),np.full(100,np.nan))
    def test_read_only_and_deterministic(self):
        def write(p, signal):
            with wave.open(str(p),'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE)
                w.writeframes((np.clip(signal,-1,1)*32767).astype('<i2').tobytes())
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); t=np.arange(16000)/RATE
            a=root/'app.wav'; m=root/'mic.wav'
            write(a,tone(t));write(m,tone(t)*.7)
            before=(a.read_bytes(),m.read_bytes())
            r1=analyze(a,m,start=0,end=2,window=2)
            r2=analyze(a,m,start=0,end=2,window=2)
            self.assertEqual(r1,r2)
            self.assertEqual(before,(a.read_bytes(),m.read_bytes()))
    def test_invalid_interval(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'a.wav'
            with wave.open(str(a),'wb') as w:
                w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE)
                w.writeframes(b'\x00\x00'*16000)
            with self.assertRaises(ValueError):
                analyze(a,a,start=0,end=2,window=.3)

if __name__=='__main__': unittest.main()
