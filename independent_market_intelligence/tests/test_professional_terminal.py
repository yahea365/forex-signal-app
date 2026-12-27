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
    assert "/api/data/free/biquote-calendar" in html
    assert "async function loadCalendar()" in html
    assert "بدون کندل یا سیگنال ساختگی" in html
    assert "PAPER ACCOUNT ACTIVE" in html


def test_root_route_serves_new_terminal_and_legacy_dashboard_is_preserved():
    base = Path(__file__).resolve().parents[1]
    main = (base / "app" / "main.py").read_text(encoding="utf-8")
    assert 'professional_terminal.html' in main
    assert 'def legacy_dashboard()' in main
    assert 'dashboard.html' in main


def test_paper_account_uses_fixed_capital_real_quotes_and_no_broker_orders():
    base = Path(__file__).resolve().parents[1]
    html = (base / "app" / "professional_terminal.html").read_text(encoding="utf-8")
    android = (base.parent / "imi-android" / "app" / "src" / "main" / "assets" / "index.html").read_text(encoding="utf-8")
    for document in (html, android):
        assert "PAPER_ACCOUNT_KEY='imi_paper_account_v1'" in document
        assert "starting_capital_usd:100,balance_usd:100" in document
        assert "lot_size:.01" in document
        assert "/api/data/free/biquote-live" in document
        assert "chief_decision_status!=='APPROVE'" in document
        assert "paper_trading_eligible!==true" in document
        assert "chief_approval_id" in document
        assert "GROSS_BEFORE_COMMISSION_SWAP_SLIPPAGE" in document
        assert "TAKE_PROFIT_1" in document
        assert "MANUAL_PAPER_CLOSE" in document
        assert "کمیسیون، Swap و لغزش کسر نشده‌اند" in document
        assert "هیچ سفارشی به بروکر ارسال نمی‌شود" in document
