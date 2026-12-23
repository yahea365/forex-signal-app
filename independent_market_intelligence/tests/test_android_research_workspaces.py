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
    assert "Provider: NOT CONFIGURED" in html
    assert "RAW_UNCOSTED_RESEARCH" in html
    assert "NOT VALIDATED" in html
    assert "هیچ پاسخ یا همکاری ساختگی" in html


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
