import unittest
from elia_ai_engine_v3 import MarketSnapshot, Bar
from elia_ai_engine_v4 import analyze_v4, _predictive_brain

def bars(start=1.08,n=240,step=0.00003):
    out=[]; p=start
    for i in range(n):
        q=p+step
        out.append(Bar(str(i),p,q+0.00005,p-0.00005,q))
        p=q
    return out

class V4Tests(unittest.TestCase):
    def test_four_engines_are_exposed(self):
        s=MarketSnapshot("EURUSD",1.08,1.0801,m5=bars(),m15=bars(),h1=bars(),h4=bars(),d1=bars())
        r=analyze_v4(s)
        self.assertEqual([x["engine"] for x in r["engines"]],["SCALP","SWING","MULTI_DAY","REVERSAL"])
    def test_predictive_brain_requires_consensus(self):
        r=_predictive_brain([
          {"signals":[{"engine":"SCALP","direction":"BUY","score":3}]},
          {"signals":[{"engine":"SWING","direction":"BUY","score":3}]},
          {"signals":[{"engine":"MULTI_DAY","direction":"SELL","score":4}]}
        ])
        self.assertEqual(r["direction"],"WAIT")
        self.assertIsNone(r["probability"])
    def test_consensus_is_not_probability(self):
        r=_predictive_brain([
          {"signals":[{"engine":"SCALP","direction":"BUY","score":3}]},
          {"signals":[{"engine":"REVERSAL","direction":"BUY","score":3}]}
        ])
        self.assertEqual(r["direction"],"BUY")
        self.assertIsNone(r["probability"])
    def test_invalid_data_blocks_prediction(self):
        s=MarketSnapshot("EURUSD",float("nan"),1.08,m5=bars(),m15=bars(),h1=bars(),h4=bars(),d1=bars())
        r=analyze_v4(s)
        self.assertEqual(r["predictive_brain"]["state"],"BLOCKED")
        self.assertFalse(r["execution_enabled"])

if __name__=="__main__": unittest.main()
