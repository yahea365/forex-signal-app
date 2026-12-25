from datetime import datetime, timedelta, timezone

import pytest

from app.research.specialist_contract import (
    build_input_manifest, validate_specialist_output, canonical_sha256,
)


def snapshot():
    return {
        "snapshot_id": "snap-1", "checksum_sha256": "a" * 64,
        "source_timestamp": "2026-01-01T10:00:00+00:00",
        "symbol": "EURUSD", "timeframe": "M5",
    }


def manifest():
    return build_input_manifest(snapshot(), "SWING", "SWING", [{
        "kind": "MARKET_SNAPSHOT", "reference": "snap-1", "sha256": "a" * 64,
    }])


def output(manifest_value):
    return {
        "contract_version": "imi-specialist-evidence-v1",
        "specialist_id": "quant-specialist-01",
        "role": "QUANT_STATISTICIAN",
        "provider_id": "approved-ai-vendor",
        "model_id": "research-model",
        "model_version": "2026-12",
        "request_sha256": manifest_value["request_sha256"],
        "snapshot_id": manifest_value["snapshot_id"],
        "snapshot_sha256": manifest_value["snapshot_sha256"],
        "family": "SWING", "horizon": "SWING",
        "as_of": "2026-01-01T10:00:00+00:00",
        "assessment": "ABSTAIN",
        "confidence": None,
        "calibration_status": "UNCALIBRATED",
        "calibration_ref": None,
        "evidence_refs": manifest_value["evidence_refs"],
        "findings": ["No calibrated independent estimate is available."],
        "dissent": [], "assumptions": ["No execution or signal authority."],
        "abstain_reason": "Independent calibration evidence is not available.",
        "latency_ms": 1500, "cost_usd": 0.01,
    }


def test_specialist_manifest_binds_exact_stored_snapshot_and_is_deterministic():
    first = manifest()
    second = manifest()
    assert first == second
    assert first["constraints"]["hard_veto_authority"] is False
    assert first["constraints"]["numeric_confidence_allowed"] is False
    assert first["constraints"]["no_signal_or_order_output"] is True


def test_specialist_output_accepts_abstention_as_unverified_advisory_evidence():
    result = validate_specialist_output(output(manifest()), manifest(), {"approved-ai-vendor"})
    assert result["assessment"] == "ABSTAIN"
    assert result["confidence"] is None


def test_specialist_output_rejects_unapproved_provider_and_input_mismatch():
    item = output(manifest())
    with pytest.raises(ValueError, match="not operator-approved"):
        validate_specialist_output(item, manifest(), set())
    item["request_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="does not match"):
        validate_specialist_output(item, manifest(), {"approved-ai-vendor"})


def test_specialist_output_rejects_uncalibrated_numeric_confidence():
    item = output(manifest())
    item["confidence"] = 0.8
    with pytest.raises(ValueError, match="uncalibrated"):
        validate_specialist_output(item, manifest(), {"approved-ai-vendor"})


def test_specialist_output_rejects_future_timestamp_and_missing_abstain_reason():
    item = output(manifest())
    item["as_of"] = "2026-01-01T10:01:00+00:00"
    with pytest.raises(ValueError, match="no later"):
        validate_specialist_output(item, manifest(), {"approved-ai-vendor"})
    item = output(manifest())
    item["abstain_reason"] = None
    with pytest.raises(ValueError, match="ABSTAIN"):
        validate_specialist_output(item, manifest(), {"approved-ai-vendor"})


def test_specialist_output_exact_schema_rejects_signal_or_raw_market_payload():
    item = output(manifest())
    item["signal"] = "BUY"
    with pytest.raises(ValueError, match="exact versioned schema"):
        validate_specialist_output(item, manifest(), {"approved-ai-vendor"})


def test_specialist_manifest_requires_verified_snapshot_reference():
    with pytest.raises(ValueError, match="exact stored market snapshot"):
        build_input_manifest(snapshot(), "SWING", "SWING", [{
            "kind": "MARKET_SNAPSHOT", "reference": "snap-other", "sha256": "b" * 64,
        }])



def test_specialist_calibrated_confidence_requires_verified_assessment_reference():
    item = output(manifest())
    item.update({
        "assessment": "SUPPORT", "abstain_reason": None,
        "confidence": 0.75, "calibration_status": "CALIBRATED",
        "calibration_ref": "c" * 64,
    })
    with pytest.raises(ValueError, match="verified scientific-assessment"):
        validate_specialist_output(item, manifest(), {"approved-ai-vendor"})
    # Even a referenced scientific assessment is not automatically a calibration report.
    calibrated_manifest = build_input_manifest(snapshot(), "SWING", "SWING", [
        {"kind": "MARKET_SNAPSHOT", "reference": "snap-1", "sha256": "a" * 64},
        {"kind": "SCIENTIFIC_ASSESSMENT", "reference": "assessment-1", "sha256": "c" * 64},
    ])
    item = output(calibrated_manifest)
    item.update({"assessment": "SUPPORT", "abstain_reason": None,
                 "confidence": 0.75, "calibration_status": "CALIBRATED",
                 "calibration_ref": "c" * 64})
    with pytest.raises(ValueError, match="verified scientific-assessment"):
        validate_specialist_output(item, calibrated_manifest, {"approved-ai-vendor"},
                                   verified_calibration_refs=set())


def test_specialist_manifest_contains_derived_features_but_no_raw_prices():
    item = snapshot()
    item["candles"] = []
    price = 1.1
    for i in range(100):
        close = price + 0.00001
        item["candles"].append({
            "timestamp": f"2026-01-01T{i % 24:02d}:00:00+00:00",
            "open": price, "high": close + 0.00002,
            "low": price - 0.00002, "close": close,
        })
        price = close
    result = build_input_manifest(item, "SCALP", "SCALP", [{
        "kind": "MARKET_SNAPSHOT", "reference": "snap-1", "sha256": "a" * 64,
    }])
    features = result["feature_bundle"]
    assert features["status"] == "DERIVED_FEATURES_AVAILABLE"
    assert features["raw_prices_included"] is False
    assert "momentum_bps" in features
    assert "close" not in features
    assert "candles" not in result


def test_specialist_feature_bundle_exposes_wave_and_liquidity_price_proxies_without_raw_prices():
    item = snapshot()
    item["candles"] = []
    price = 1.1
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    pattern = [0.0, 0.001, 0.0002, 0.0013, 0.0004, 0.0015, 0.0005, 0.0017]
    for i in range(120):
        delta = pattern[i % len(pattern)] * (1 if (i // len(pattern)) % 2 == 0 else -1)
        close = price + delta
        high = max(price, close) + 0.0002
        low = min(price, close) - 0.0002
        if i == 119:
            high += 0.0007
        item["candles"].append({
            "timestamp": (start + timedelta(minutes=5 * i)).isoformat(),
            "open": price, "high": high, "low": low, "close": close,
        })
        price = close
    result = build_input_manifest(item, "SCALP", "SCALP", [{
        "kind": "MARKET_SNAPSHOT", "reference": "snap-1", "sha256": "a" * 64,
    }])
    features = result["feature_bundle"]
    assert "wave_structure_proxy" in features
    assert features["wave_structure_proxy"]["pivot_count"] >= 0
    assert "recent_pivots" in features["wave_structure_proxy"]
    proxies = features["liquidity_sweep_price_proxies"]
    assert 0.0 <= proxies["upper_wick_fraction"] <= 1.0
    assert 0.0 <= proxies["lower_wick_fraction"] <= 1.0
    assert proxies["interpretation_limit"].startswith("Observable OHLC proxies only")
