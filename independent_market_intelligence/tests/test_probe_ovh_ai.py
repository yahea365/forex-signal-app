import json

from scripts import probe_ovh_ai


def test_external_ai_smoke_probe_skips_without_explicit_approval(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("IMI_EXTERNAL_AI_SMOKE_APPROVED", raising=False)
    monkeypatch.setenv("IMI_EXTERNAL_AI_RECEIPT_PATH", str(tmp_path / "receipt.jsonl"))

    def forbidden_network_call(*args, **kwargs):
        raise AssertionError("external network call must not occur without explicit approval")

    monkeypatch.setattr(probe_ovh_ai, "urlopen", forbidden_network_call)
    assert probe_ovh_ai.main() == 0
    output = capsys.readouterr().out
    assert "SKIPPED_NO_EXPLICIT_APPROVAL" in output

    receipt = json.loads((tmp_path / "receipt.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert receipt["status"] == "SKIPPED_NO_EXPLICIT_APPROVAL"
    assert receipt["payload_scope"] == "NONE"
    assert receipt["http_response_received"] is False
    assert receipt["market_data_sent"] is False
    assert receipt["user_data_sent"] is False

def test_external_ai_smoke_probe_requires_cost_approval_even_if_smoke_is_enabled(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("IMI_EXTERNAL_AI_SMOKE_APPROVED", "true")
    monkeypatch.setenv("IMI_EXTERNAL_AI_COST_APPROVED", "false")
    monkeypatch.setenv("IMI_EXTERNAL_AI_RECEIPT_PATH", str(tmp_path / "receipt.jsonl"))

    def forbidden_network_call(*args, **kwargs):
        raise AssertionError("external network call must not occur without cost approval")

    monkeypatch.setattr(probe_ovh_ai, "urlopen", forbidden_network_call)
    assert probe_ovh_ai.main() == 0
    assert "SKIPPED_NO_EXPLICIT_APPROVAL" in capsys.readouterr().out
