from datetime import datetime, timezone

import pytest
from fastapi import HTTPException


def _event():
    return {
        "id":"a:release-1", "eventId":"a:series-1",
        "time":"2026-12-28T13:30:00Z", "countryCode":"US", "currency":"USD",
        "name":"Consumer Price Index", "importance":"high", "type":"indicator",
        "sector":"prices", "unit":"percent", "multiplier":"1",
        "actual":None, "forecast":2.7, "previous":2.6, "revisedPrevious":None,
        "timeMode":"tentative", "sourceUrl":"https://www.bls.gov/",
        "source":"biquote",
    }


def test_economic_calendar_fetch_persists_source_values_and_nulls(tmp_path, monkeypatch):
    import app.research.economic_calendar_api as api

    monkeypatch.setenv("IMI_ENV","development")
    monkeypatch.delenv("IMI_API_TOKEN",raising=False)
    monkeypatch.setattr(api,"DATA_DIR",tmp_path)
    monkeypatch.setattr(api,"DB_PATH",tmp_path/"economic_calendar.sqlite3")
    captured={}
    def fake_request(path,params,client):
        captured.update(path=path,params=params)
        return [_event()]
    monkeypatch.setattr(api,"_request_json",fake_request)

    result=api.get_economic_calendar(
        from_date="2026-12-27",to_date="2026-12-31",countries="US,EU",currencies="USD",
        importance="high",event_type="indicator",limit=20,authorization=None,
    )

    assert captured["path"]=="/api/calendar"
    assert captured["params"]["countries"]=="US,EU"
    assert result["count"]==1
    assert result["requested_currencies"] == ["USD"]
    item=result["items"][0]
    assert item["actual"] is None
    assert item["forecast"]==2.7
    assert item["previous"]==2.6
    assert item["time_is_exact"] is False
    assert result["feed_completeness"]=="NOT_INDEPENDENTLY_VERIFIED"
    assert result["ledger_status"]=="PERSISTED_APPEND_ONLY"
    assert result["snapshot_id"].startswith("ECON-CALENDAR-")
    assert len(result["checksum_sha256"])==64


def test_economic_calendar_rejects_bad_provider_payload(tmp_path, monkeypatch):
    import app.research.economic_calendar_api as api

    monkeypatch.setenv("IMI_ENV","development")
    monkeypatch.delenv("IMI_API_TOKEN",raising=False)
    monkeypatch.setattr(api,"DATA_DIR",tmp_path)
    monkeypatch.setattr(api,"DB_PATH",tmp_path/"economic_calendar.sqlite3")
    invalid=_event()
    invalid["actual"]=float("nan")
    monkeypatch.setattr(api,"_request_json",lambda *args:[invalid])

    with pytest.raises(HTTPException) as exc:
        api.get_economic_calendar(
            from_date="2026-12-27",to_date="2026-12-31",countries="US",
            importance=None,event_type=None,limit=20,authorization=None,
        )
    assert exc.value.status_code==502
    assert "actual" in exc.value.detail


def test_economic_calendar_rejects_invalid_date_range(tmp_path, monkeypatch):
    import app.research.economic_calendar_api as api
    monkeypatch.setenv("IMI_ENV","development")
    monkeypatch.delenv("IMI_API_TOKEN",raising=False)
    monkeypatch.setattr(api,"DATA_DIR",tmp_path)
    with pytest.raises(HTTPException) as exc:
        api.get_economic_calendar(
            from_date="2026-12-31",to_date="2026-12-27",countries=None,
            importance=None,event_type=None,limit=20,authorization=None,
        )
    assert exc.value.status_code==422


def test_calendar_snapshot_ledger_is_append_only(tmp_path, monkeypatch):
    import sqlite3
    import app.research.economic_calendar_api as api
    monkeypatch.setattr(api,"DATA_DIR",tmp_path)
    monkeypatch.setattr(api,"DB_PATH",tmp_path/"economic_calendar.sqlite3")
    stored=api._persist({
        "provider_id":api.PROVIDER_ID,"retrieved_at":datetime.now(timezone.utc).isoformat(),
        "items":[_event()],
    })
    with sqlite3.connect(tmp_path/"economic_calendar.sqlite3") as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM economic_calendar_snapshots WHERE snapshot_id=?",(stored["snapshot_id"],))


def test_economic_calendar_alerts_are_source_backed_and_exact_time_only(monkeypatch):
    import app.research.economic_calendar_api as api
    now=datetime.now(timezone.utc)
    exact={
        "event_row_id":"a:1","event_id":"a:series","title":"Federal Reserve Interest Rate Decision",
        "currency":"USD","country_code":"US","importance":"high",
        "scheduled_at":(now+__import__("datetime").timedelta(minutes=4)).isoformat(),
        "time_is_exact":True,"actual":None,"forecast":None,"previous":None,
    }
    tentative={**exact,"event_row_id":"a:2","title":"Tentative CPI Release","time_is_exact":False}
    monkeypatch.setenv("IMI_ENV","development")
    monkeypatch.delenv("IMI_API_TOKEN",raising=False)
    monkeypatch.setattr(api,"_fetch_range",lambda *args,**kwargs:{
        "items":[exact,tentative],"snapshot_id":"CAL-SNAPSHOT","checksum_sha256":"a"*64,
    })
    result=api.get_economic_calendar_alerts(window_minutes=30,authorization=None)
    assert result["count"]==1
    assert result["items"][0]["alert_stage"]=="T-5"
    assert result["items"][0]["central_bank_event"] is True
    assert result["items"][0]["related_pairs"]
    assert result["delivery"]=="IN_APP_API_ONLY_NO_PUSH_NOTIFICATION_CONFIGURED"
    assert result["items"][0]["forecast"] is None
