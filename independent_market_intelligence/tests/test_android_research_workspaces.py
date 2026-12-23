from pathlib import Path


def test_android_terminal_exposes_all_five_research_workspaces():
    root = Path(__file__).resolve().parents[2]
    html = (root / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    for page in ("dataLab", "modelLab", "aiCouncil", "families", "inventor"):
        assert f'id="{page}" class="page"' in html
        assert f'data-page="{page}"' in html
    for function in (
        "function runDataLab", "function renderAICouncil",
        "function renderFamilyEngines", "function runInventorExperiment",
    ):
        assert function in html


def test_android_terminal_does_not_fake_external_ai_or_research_validation():
    root = Path(__file__).resolve().parents[2]
    html = (root / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    assert "DISCONNECTED" in html
    assert "backendHealth?.external_ai_reviewer==='CONFIGURED'" in html
    assert "NOT INDEPENDENTLY CONNECTED" in html
    assert "RAW_UNCOSTED_RESEARCH" in html
    assert "NOT VALIDATED" in html
    assert "هیچ پاسخ ساختگی نمایش داده نمی‌شود" in html


def test_android_terminal_can_pair_with_authenticated_backend_without_persisting_api_token():
    root = Path(__file__).resolve().parents[2]
    html = (root / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    assert 'id="connection" class="page"' in html
    assert "function nativeApiRequest" in html
    assert "function connectBackend" in html
    assert "window.imiNative.request(base,path,token,method,body||'',id)" in html
    assert "localStorage.setItem('imi_backend_url',base)" in html
    assert "localStorage.setItem('imi_backend_token'" not in html
    assert "if(backendConnected&&backendBase&&backendToken)" in html


def test_android_terminal_uses_approved_family_timeframes_in_local_mode():
    root = Path(__file__).resolve().parents[2]
    html = (root / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    assert "const families=[['SCALP','M5'],['SWING','M15'],['MULTI_DAY','H1'],['FUTURE_TURNING_POINT','D1']]" in html


def test_android_signal_families_use_distinct_strategy_branches():
    root = Path(__file__).resolve().parents[2]
    html = (root / "imi-android/app/src/main/assets/index.html").read_text(encoding="utf-8")
    assert "if(family==='SCALP')" in html
    assert "else if(family==='SWING')" in html
    assert "else if(family==='MULTI_DAY')" in html
    assert "turning-point-rsi-exhaustion-reversal-ema20-v2" in html
    assert "scalp-ema9-21-rsi14-breakout8-atr16-v2" in html
    assert "swing-ema20-50-rsi14-regime-atr16-v2" in html
    assert "multiday-ema50-200-rsi14-regime-atr16-v2" in html
