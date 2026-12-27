from pathlib import Path


def test_professional_terminal_has_requested_pages_and_real_data_contracts():
    base = Path(__file__).resolve().parents[1]
    html = (base / "app" / "professional_terminal.html").read_text(encoding="utf-8")
    for page in ("signals", "charts", "dxy", "news", "audit", "paper", "reports"):
        assert f'id="{page}" class="page"' in html
        assert f'data-page="{page}"' in html
    for field in ("نقطه / محدوده ورود", "حد ضرر SL", "اهداف رنگی", "۰٫۰۱ لات", "۱۰۰ دلار"):
        assert field in html or field.replace("۰٫۰۱", "0.01").replace("۱۰۰", "100") in html
    assert "/api/data/free/biquote-ohlc?symbol=" in html
    assert "/api/data/free/biquote-ohlc?symbol=DXY&timeframe=D1" in html
    assert "scanNow(this)" in html
    assert "researchCandidateList" in html
    assert "Entry / SL / TP تا زمانی" in html
    assert "/api/data/free/biquote-news" in html
    assert "/api/economic-calendar?" in html
    assert "async function loadCalendar()" in html
    assert "بدون کندل یا سیگنال ساختگی" in html
    assert "SERVER PAPER LEDGER" in html
    assert "/api/paper-trading/account" in html


def test_root_route_serves_new_terminal_and_legacy_dashboard_is_preserved():
    base = Path(__file__).resolve().parents[1]
    main = (base / "app" / "main.py").read_text(encoding="utf-8")
    assert 'professional_terminal.html' in main
    assert 'def legacy_dashboard()' in main
    assert 'dashboard.html' in main


def test_paper_account_uses_persistent_server_ledger_real_quotes_and_no_broker_orders():
    base = Path(__file__).resolve().parents[1]
    html = (base / "app" / "professional_terminal.html").read_text(encoding="utf-8")
    android = (base.parent / "imi-android" / "app" / "src" / "main" / "assets" / "index.html").read_text(encoding="utf-8")
    for document in (html, android):
        assert "PAPER_ACCOUNT_KEY" not in document
        assert "generateLocalSignals" not in document
        assert "signal_emission:'DISABLED'" not in document
        assert "معاملات زنده: غیرفعال" not in document
        assert "انتشار سیگنال: غیرفعال" not in document
        assert "/api/paper-trading/account" in document
        assert "/api/paper-trading/positions/open" in document
        assert "/api/paper-trading/positions/" in document
        assert "/api/paper-trading/market-snapshot" in document
        assert "paper_trading_eligible" in document
        assert "chief_decision_status" in document
        assert "chief_approval_id" in document
        assert "paperCommission" in document
        assert "paperSlippage" in document
        assert "paperSwap" in document
        assert "SERVER PAPER LEDGER" in document
        assert "Spread از Bid/Ask تازه BiQuote در سمت سرور" in document
        assert "هیچ سفارش بروکری ارسال نمی‌شود" in document


def test_android_signal_generation_is_backend_only_and_candidates_wait_for_chief():
    from pathlib import Path
    html = (Path(__file__).parents[2] / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    assert "api('/api/signals/generate',{method:'POST'})" in html
    assert "generateLocalSignals" not in html
    assert "PENDING_CHIEF_REVIEW" in html
    assert "هیچ داده محلی یا شبیه‌سازی‌شده" in html
    assert "completed_scans:12" not in html


def test_android_family_primary_timeframes_match_shared_contract():
    from pathlib import Path
    from app.research.family_contract import FAMILY_TIMEFRAMES
    html = (Path(__file__).parents[2] / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    assert FAMILY_TIMEFRAMES == {
        "SCALP": "M5", "SWING": "H1", "MULTI_DAY": "D1", "FUTURE_TURNING_POINT": "M15",
    }
    assert "const families=[['SCALP','M5'],['SWING','H1'],['MULTI_DAY','D1'],['FUTURE_TURNING_POINT','M15']]" in html


def test_economic_calendar_ui_uses_persisted_source_labelled_backend():
    base = Path(__file__).resolve().parents[1]
    html = (base / "app" / "professional_terminal.html").read_text(encoding="utf-8")
    android = (base.parent / "imi-android" / "app" / "src" / "main" / "assets" / "index.html").read_text(encoding="utf-8")
    for document in (html, android):
        assert "/api/economic-calendar?" in document
        assert "coverage_status" in document
        assert "ledger_status" in document
        assert "time_is_exact" in document
        assert "/api/economic-calendar/alerts?window_minutes=120" in document
        assert "calendarAlerts" in document
        assert "calendarFrom" in document
        assert "calendarTo" in document
        assert "calendarCountries" in document
        assert "calendarCurrencies" in document
        assert "toLocaleString()" in document
        assert "resolvedOptions().timeZone" in document
        assert "actual" in document and "forecast" in document and "previous" in document
        assert "مقدار فرضی نمایش داده نمی‌شود" in document or "مقدار فرضی" in document
