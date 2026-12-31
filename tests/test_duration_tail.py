"""Exact long-duration tail DP parity; research candidate never auto-promoted."""
import unittest
import numpy as np
from aegisub_ai.v2.duration_tail import sliding_max, duration_tail_max, TailPrior, VERSION


class DurationTailTests(unittest.TestCase):
    def test_sliding_max_matches_scalar_windows(self):
        rng=np.random.default_rng(73)
        for n in (12,27,100,300):
            for width in (1,3,10,n):
                x=rng.integers(-8,9,size=n).astype(float)
                vals,ptr=sliding_max(x,width)
                for i in range(n-width+1):
                    self.assertTrue(i<=ptr[i]<i+width)
                    self.assertEqual(vals[i],max(x[i:i+width]))
                    self.assertEqual(vals[i],x[ptr[i]])

    def test_duration_tail_exact_bruteforce(self):
        rng=np.random.default_rng(73)
        for n in (12,27,100):
            for cap in (10,19,49,103):
                for slope in (.01,.1,.5):
                    x=rng.normal(size=n+1);x[rng.random(n+1)<.25]=-np.inf
                    idx=np.arange(n+1,dtype=np.int32);penalties=np.arange(6)*.1-1
                    vals,ptr=duration_tail_max(x,idx,penalties,cap,slope)
                    for end in range(4,n+1):
                        def value(start):
                            d=end-start
                            return x[start]+(penalties[d-4] if d<10 else -slope*max(0,d-cap))
                        expected=max(value(start) for start in range(end-3))
                        self.assertTrue(0<=ptr[end-4]<=end-4)
                        self.assertTrue(np.isclose(vals[end-4],expected))
                        self.assertTrue(np.isclose(value(ptr[end-4]),expected))

    def test_soft_tail_keeps_final_note_flexible(self):
        profile={"version":VERSION,"tail":{"95":{"0":{"cap":29,"scale":13.},"1":{"cap":105,"scale":36.}}}}
        short={"version":"duration-1","table":{"0":[0.]*6,"1":[0.]*6}}
        p=TailPrior(short,4.,profile,95,6.)
        self.assertEqual(p.tail("ka",False)[0],29)
        self.assertEqual(p.tail("ka",True)[0],105)
        self.assertGreater(p.tail("ka",False)[1],p.tail("ka",True)[1])
        with self.assertRaises(ValueError):TailPrior(short,4.,profile,95,99.)


if __name__=="__main__":unittest.main()
