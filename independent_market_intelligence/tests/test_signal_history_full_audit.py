from app.signals import SignalStore
from app.audit.daily import build_daily_audit


def test_signal_history_reader_and_daily_audit_cover_more_than_500_rows(tmp_path):
    store = SignalStore(str(tmp_path / "signals.sqlite3"))
    for index in range(510):
        store.add({
            "family": "SCALP",
            "symbol": "EURUSD",
            "direction": "WAIT",
            "horizon": "M5",
            "rationale": f"history fixture {index}",
        })

    # The legacy API list remains bounded for interactive callers.
    assert len(store.list(limit=500)) == 500
    assert len(store.list_all(batch_size=125)) == 510

    report = build_daily_audit(store)
    assert report["signals_reviewed"] == 510
    assert report["per_family"]["SCALP"]["total"] == 510
