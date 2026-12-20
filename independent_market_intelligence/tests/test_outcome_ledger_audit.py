from datetime import datetime, timezone

import pytest

from app.audit.outcome_ledger_audit import build_outcome_ledger_audit
from app.research.outcome_ledger import OutcomeLedger


def _candidate(candidate_id, family="SCALP", direction="BUY", symbol="EURUSD",
               session="LONDON", tool="engine-v1"):
    return {
        "candidate_id": candidate_id,
        "family": family,
        "symbol": symbol,
        "prediction": {"direction": direction},
        "market_context": {
            "session": session, "regime": "TRENDING",
            "event_context": "NO_EVENT", "event_type": "UNKNOWN",
        },
        "engine_version": tool,
        "scientific_status": "RESEARCH_ONLY",
    }


def _outcome(candidate_id, net, correct, status="RESOLVED"):
    return {
        "candidate_id": candidate_id, "status": status,
        "net_return_bps": net, "direction_correct": correct,
    }


def test_audit_covers_all_registered_candidates_and_net_outcomes(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    ledger.append("CANDIDATE_REGISTERED", "c1", _candidate("c1"))
    ledger.append("OUTCOME_RESOLVED", "c1", _outcome("c1", 12.0, True))
    ledger.append("CANDIDATE_REGISTERED", "c2", _candidate(
        "c2", direction="SELL", session="NEW_YORK", tool="engine-v2"
    ))
    ledger.append("OUTCOME_RESOLVED", "c2", _outcome("c2", -4.0, False))
    ledger.append("CANDIDATE_REGISTERED", "c3", _candidate(
        "c3", family="SWING", direction="ABSTAIN"
    ))

    result = build_outcome_ledger_audit(ledger)
    assert result["ledger_integrity"]["valid"] is True
    assert result["registered_candidates"] == 3
    assert result["resolved_outcomes"] == 2
    assert result["pending_candidates"] == 1
    assert result["per_family"]["SCALP"]["resolved_directional"] == 2
    assert result["per_family"]["SCALP"]["net_positive_rate"] == 0.5
    assert result["per_family"]["SCALP"]["observed_net_win_rate"] == 0.5
    assert result["per_family"]["SCALP"]["net_winners"] == 1
    assert result["per_family"]["SCALP"]["net_losers"] == 1
    assert result["per_family"]["SCALP"]["net_expectancy_bps"] == 4.0
    assert result["per_family"]["SWING"]["abstentions"] == 1
    assert result["tool_attribution"]
    assert result["trading"] == "DISABLED"


def test_audit_does_not_count_abstentions_as_directional_wins(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    ledger.append("CANDIDATE_REGISTERED", "abstain", _candidate(
        "abstain", direction="ABSTAIN"
    ))
    ledger.append("OUTCOME_RESOLVED", "abstain", _outcome(
        "abstain", None, None, status="ABSTENTION_OUTCOME_RECORDED"
    ))
    result = build_outcome_ledger_audit(ledger)
    assert result["per_family"]["SCALP"]["resolved_directional"] == 0
    assert result["per_family"]["SCALP"]["net_positive_rate"] is None
    assert result["per_family"]["SCALP"]["abstentions"] == 1


def test_audit_refuses_corrupt_ledger_and_reports_orphan_outcomes(tmp_path):
    ledger = OutcomeLedger(str(tmp_path / "outcomes.sqlite3"))
    ledger.append("OUTCOME_RESOLVED", "orphan", _outcome("orphan", 1.0, True))
    result = build_outcome_ledger_audit(ledger)
    assert result["orphan_outcomes"] == ["orphan"]
    assert result["registered_candidates"] == 0

    class CorruptLedger:
        def verify(self):
            return {"valid": False, "reason": "tampered"}

    with pytest.raises(RuntimeError, match="integrity"):
        build_outcome_ledger_audit(CorruptLedger())


def test_nightly_daily_audit_embeds_candidate_ledger_review(tmp_path):
    from app.audit.daily import build_daily_audit

    class EmptySignalStore:
        def list(self, limit=500):
            return []

    ledger = OutcomeLedger(str(tmp_path / "nightly-outcomes.sqlite3"))
    ledger.append("CANDIDATE_REGISTERED", "nightly-1", _candidate("nightly-1"))
    report = build_daily_audit(
        EmptySignalStore(), outcome_ledger=ledger,
        now=datetime(2026, 12, 20, tzinfo=timezone.utc),
    )
    audit = report["candidate_outcome_ledger"]
    assert audit["registered_candidates"] == 1
    assert audit["pending_candidates"] == 1
    assert audit["per_family"]["SCALP"]["candidates"] == 1


def test_nightly_invention_diagnostics_use_cost_aware_candidate_outcomes():
    from app.research.autonomy import _candidate_observations_for_nightly_review

    audit = {"observations": [
        {
            "candidate_id": "winner", "family": "SCALP",
            "prediction_direction": "BUY", "outcome_status": "RESOLVED",
            "net_return_bps": 2.5, "session": "LONDON",
        },
        {
            "candidate_id": "loser", "family": "SCALP",
            "prediction_direction": "SELL", "outcome_status": "RESOLVED",
            "net_return_bps": -3.0, "session": "NEW_YORK",
        },
        {
            "candidate_id": "pending", "family": "SWING",
            "prediction_direction": "BUY", "outcome_status": "PENDING",
            "net_return_bps": None, "session": "ASIA",
        },
        {
            "candidate_id": "abstain", "family": "MULTI_DAY",
            "prediction_direction": "ABSTAIN",
            "outcome_status": "ABSTENTION_OUTCOME_RECORDED",
            "net_return_bps": None, "session": "UNKNOWN",
        },
    ]}
    rows = _candidate_observations_for_nightly_review(audit)
    assert [row["status"] for row in rows] == [
        "HIT_TP", "HIT_SL", "ACTIVE", "WAIT"
    ]
    assert all(row["source"] == "IMMUTABLE_CANDIDATE_OUTCOME_LEDGER" for row in rows)
