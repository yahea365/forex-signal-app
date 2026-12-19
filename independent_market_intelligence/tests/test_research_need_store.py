from app.research.research_need_store import ResearchNeedStore


def report(need):
    return {"mode": "DETERMINISTIC_RESEARCH_NEED_DETECTION", "needs": [need]}


def need(evidence=100):
    return {
        "need_id": "NEED-STABLE-1",
        "need_type": "NEGATIVE_NET_ECONOMICS",
        "context": {"family": "SCALP", "symbol": "EURUSD", "session": "LONDON"},
        "evidence": {"accepted_closed_trades": evidence},
    }


def test_need_events_are_append_only_and_exact_duplicates_are_idempotent(tmp_path):
    store = ResearchNeedStore(str(tmp_path / "needs.sqlite3"))
    first = store.add_report(report(need(100)))
    second = store.add_report(report(need(100)))
    assert first["inserted"] == 1
    assert second["duplicates_ignored"] == 1
    assert store.count() == 1


def test_new_evidence_for_same_need_creates_a_new_immutable_event(tmp_path):
    store = ResearchNeedStore(str(tmp_path / "needs.sqlite3"))
    store.add_report(report(need(100)))
    store.add_report(report(need(150)))
    events = store.list(need_id="NEED-STABLE-1")
    assert len(events) == 2
    assert {item["evidence"]["accepted_closed_trades"] for item in events} == {100, 150}


def test_need_store_rejects_malformed_reports(tmp_path):
    store = ResearchNeedStore(str(tmp_path / "needs.sqlite3"))
    import pytest
    with pytest.raises(ValueError):
        store.add_report({"mode": "WRONG", "needs": []})
    with pytest.raises(ValueError):
        store.add_report(report({"need_type": "MISSING_ID"}))
