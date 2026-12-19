from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import pytest

from app.data.snapshot_registry import SnapshotRegistry
from app.research.tool_comparison_registry import ToolComparisonRegistry
from app.research.tool_invention import invent_tool_candidates


def _market_snapshot(tmp_path, count=2000):
    start = datetime(2026, 1, 5, tzinfo=timezone.utc)
    candles = []
    close = 1.1
    for i in range(count):
        close += 0.00004 + 0.00003 * ((i % 17) - 8) / 8
        op = close - 0.00001
        candles.append({
            "timestamp": (start + timedelta(minutes=15 * i)).isoformat(),
            "open": op, "high": max(op, close) + 0.00012,
            "low": min(op, close) - 0.00010, "close": close,
            "spread_bps": 0.8,
        })
    payload = {
        "snapshot_id": "SNAP-COMPARE-1", "symbol": "EURUSD", "timeframe": "M15",
        "source": "VendorHistoricalFeed", "source_timestamp": candles[-1]["timestamp"],
        "candles": candles,
    }
    store = SnapshotRegistry(str(tmp_path / "snapshots.sqlite3"))
    store.save(payload)
    return store.get(payload["snapshot_id"])


def _frozen_specs():
    features = ["MOMENTUM_Z", "SESSION_VOLATILITY_PERCENTILE", "SPREAD_BPS",
                "EMA_ALIGNMENT", "ATR_PCT", "WICK_REJECTION", "RSI", "DXY_RETURN_Z"]
    first = invent_tool_candidates("SCALP", "LONDON", "TRENDING", features)
    second = invent_tool_candidates("SCALP", "LONDON", "RANGING", features)
    candidate = next(x for x in first if x["tool_name"] == "SESSION_NORMALIZED_MOMENTUM")
    incumbent = next(x for x in second if x["tool_name"] == "SESSION_NORMALIZED_MOMENTUM")
    for spec in (candidate, incumbent):
        spec["buy_rules"] = [{"feature": name, "operator": "gte", "threshold": -1e9}
                             for name in spec["required_features"]]
        spec["sell_rules"] = [{"feature": name, "operator": "gte", "threshold": 1e9}
                              for name in spec["required_features"]]
        fingerprint_payload = {key: spec.get(key) for key in (
            "dsl_version", "family", "session", "market_regime", "tool_name",
            "required_features", "buy_rules", "sell_rules")}
        canonical = json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":"))
        spec["tool_id"] = "IMI-" + sha256(canonical.encode()).hexdigest()[:16].upper()
    return candidate, incumbent


def test_comparison_registry_freezes_specs_and_evaluates_once(tmp_path):
    snapshot = _market_snapshot(tmp_path)
    candidate, incumbent = _frozen_specs()
    registry = ToolComparisonRegistry(str(tmp_path / "comparisons.sqlite3"))
    registration = registry.register({
        "snapshot_id": snapshot["snapshot_id"],
        "source_license_review_status": "APPROVED_BY_OPERATOR",
        "source_license_reference": "Vendor terms reviewed by operator",
        "candidate_spec": candidate,
        "incumbent_spec": incumbent,
        "oos_start_index": 60,
        "horizon_bars": 1,
        "fold_count": 3,
        "timestamp_semantics": "BAR_CLOSE",
        "commission_bps": 0.1,
        "slippage_bps": 0.1,
        "swap_bps": 0.0,
        "oos_attestation": "I attest that the locked final segment was not used to invent, tune, or select either frozen candidate tool.",
    }, snapshot)
    assert registration["status"] == "PREREGISTERED_ONE_SHOT"
    assert registration["oos_cases"] >= 100
    result = registry.evaluate_once(registration["comparison_id"], snapshot)
    assert result["comparison_protocol"]["final_holdout_evaluated_once"] is True
    assert result["metrics"]["oos_sample_size"] == registration["oos_cases"]
    assert result["policy"]["trade_execution"] == "DISABLED"
    repeated = registry.evaluate_once(registration["comparison_id"], snapshot)
    assert repeated["evaluation_record_status"] == "ALREADY_EVALUATED_IMMUTABLE"


def test_comparison_registry_rejects_modified_snapshot_and_spec(tmp_path):
    snapshot = _market_snapshot(tmp_path)
    candidate, incumbent = _frozen_specs()
    registry = ToolComparisonRegistry(str(tmp_path / "comparisons.sqlite3"))
    record = {
        "snapshot_id": snapshot["snapshot_id"],
        "source_license_review_status": "APPROVED_BY_OPERATOR",
        "source_license_reference": "Vendor terms reviewed by operator",
        "candidate_spec": candidate,
        "incumbent_spec": incumbent,
        "oos_start_index": 60,
        "horizon_bars": 1,
        "timestamp_semantics": "BAR_CLOSE",
        "commission_bps": 0.1, "slippage_bps": 0.1, "swap_bps": 0.0,
        "oos_attestation": "I attest that this locked final segment was not used during candidate development.",
    }
    registration = registry.register(record, snapshot)
    changed = dict(snapshot)
    changed["checksum_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="checksum"):
        registry.evaluate_once(registration["comparison_id"], changed)


def test_comparison_registry_blocks_synthetic_sources(tmp_path):
    snapshot = _market_snapshot(tmp_path)
    snapshot["source"] = "synthetic-fixture"
    candidate, incumbent = _frozen_specs()
    registry = ToolComparisonRegistry(str(tmp_path / "comparisons.sqlite3"))
    with pytest.raises(ValueError, match="synthetic"):
        registry.register({
            "snapshot_id": snapshot["snapshot_id"],
            "source_license_review_status": "APPROVED_BY_OPERATOR",
            "source_license_reference": "Vendor terms reviewed by operator",
            "candidate_spec": candidate, "incumbent_spec": incumbent,
            "oos_start_index": 60, "horizon_bars": 1,
            "timestamp_semantics": "BAR_CLOSE",
            "commission_bps": 0.1, "slippage_bps": 0.1, "swap_bps": 0.0,
            "oos_attestation": "I attest that this locked final segment was not used during candidate development.",
        }, snapshot)


def test_comparison_registry_blocks_unreviewed_source_license(tmp_path):
    snapshot = _market_snapshot(tmp_path)
    candidate, incumbent = _frozen_specs()
    registry = ToolComparisonRegistry(str(tmp_path / "comparisons.sqlite3"))
    with pytest.raises(ValueError, match="APPROVED_BY_OPERATOR"):
        registry.register({
            "snapshot_id": snapshot["snapshot_id"],
            "candidate_spec": candidate, "incumbent_spec": incumbent,
            "oos_start_index": 60, "horizon_bars": 1,
            "timestamp_semantics": "BAR_CLOSE",
            "commission_bps": 0.1, "slippage_bps": 0.1, "swap_bps": 0.0,
            "oos_attestation": "I attest that this locked final segment was not used during candidate development.",
        }, snapshot)
