from pathlib import Path


def test_dashboard_exposes_wave_anatomy_as_research_only_action():
    html = (Path(__file__).resolve().parents[1] / "app" / "dashboard.html").read_text(
        encoding="utf-8"
    )
    assert 'onclick="analyzeWave()"' in html
    assert "async function analyzeWave()" in html
    assert "/wave-anatomy" in html
    assert "نه پیش‌بینی قطعی، نه سیگنال" in html
    assert r"}\nasync function loadExperiments" not in html
