import unittest
from app.research.research_supervisor import (
    audit_closed_outcomes, propose_adaptation, supervise_family_decisions,
)


def row(outcome, net, family="SCALP", session="LONDON", tool="MOMENTUM"):
    return {"outcome_id":str(outcome),"snapshot_id":"snap-1","preregistration_id":"pre-1",
            "status":"CLOSED","is_oos":True,"net_return_bps":net,
            "family":family,"symbol":"EURUSD","session":session,
            "regime":"TRENDING","tool_id":tool}


class ResearchSupervisorTests(unittest.TestCase):
    def test_outcome_audit_stratifies_family_session_tool(self):
        report=audit_closed_outcomes([row(i, 2 if i%2 else -1) for i in range(40)], min_n=30)
        group=report["reports"][0]
        self.assertEqual(group["n"],40)
        self.assertEqual(group["context"]["family"],"SCALP")
        self.assertEqual(group["context"]["session"],"LONDON")
        self.assertAlmostEqual(group["win_rate"],0.5)
        self.assertEqual(group["status"],"DESCRIPTIVE_ONLY")

    def test_non_oos_and_duplicate_outcomes_ignored(self):
        rows=[row("a",2),row("a",2),row("b",1)]
        rows[-1]["is_oos"]=False
        report=audit_closed_outcomes(rows)
        self.assertEqual(report["ignored_rows"],2)
        self.assertEqual(report["reports"][0]["n"],1)

    def test_missing_provenance_is_not_counted(self):
        item=row("a",1); item.pop("snapshot_id")
        self.assertEqual(audit_closed_outcomes([item])["ignored_rows"],1)

    def test_adaptation_never_switches_tools_automatically(self):
        audit={"reports":[{"n":150,"status":"DESCRIPTIVE_ONLY","mean_net_bps":2,
                           "expectancy_bps":1,"context":{"family":"SWING"}}]}
        result=propose_adaptation(audit)
        self.assertFalse(result["automatic_tool_switch"])
        self.assertEqual(result["proposals"][0]["action"],"PREREGISTER_CHALLENGER")
        self.assertFalse(result["proposals"][0]["operational_switch_authorized"])

    def test_four_family_coverage_and_no_live_signal(self):
        decisions=[{"family":f,"research_verdict":"WATCHLIST"} for f in
                   ("SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT")]
        result=supervise_family_decisions(decisions,[],"snapshot-1","2026-12-19T10:00:00Z")
        self.assertEqual(len(result["family_decisions"]),4)
        self.assertTrue(result["family_isolation"])
        self.assertEqual(result["signal_delivery"],"DISABLED")

    def test_unknown_family_rejected(self):
        with self.assertRaises(ValueError):
            supervise_family_decisions([{"family":"OTHER"}],[],"s","t")


if __name__=="__main__":
    unittest.main()
