import json
import sqlite3

import pytest

from app.research.paper_trading_api import _load, _store, DB_PATH, DATA_DIR


def test_paper_replay_registry_is_append_only_and_checksum_verified(tmp_path, monkeypatch):
    path = tmp_path / "paper.sqlite3"
    monkeypatch.setattr("app.research.paper_trading_api.DB_PATH", path)
    monkeypatch.setattr("app.research.paper_trading_api.DATA_DIR", tmp_path)
    payload = {
        "simulator_id": "IMI-PAPER-SIM-001", "status": "RESEARCH_ONLY",
        "trades_received": 1, "starting_capital_usd": 100.0,
        "ending_equity_usd": 101.0, "net_pnl_usd": 1.0,
    }
    stored = _store(payload)
    assert _load(stored["run_id"]) == stored
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE paper_replays SET ending_equity_usd=0 WHERE run_id=?",
                       (stored["run_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM paper_replays WHERE run_id=?", (stored["run_id"],))
        row = db.execute("SELECT result_json FROM paper_replays WHERE run_id=?",
                         (stored["run_id"],)).fetchone()
        tampered = json.loads(row[0])
        tampered["ending_equity_usd"] = 9999
        db.execute("DROP TRIGGER paper_replays_no_update")
        db.execute("UPDATE paper_replays SET result_json=? WHERE run_id=?",
                   (json.dumps(tampered), stored["run_id"]))
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        _load(stored["run_id"])
