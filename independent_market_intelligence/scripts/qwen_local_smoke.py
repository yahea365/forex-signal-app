#!/usr/bin/env python3
"""One-shot live Ollama inference smoke through the IMI local reviewer adapter.

Uses a non-market, synthetic contract fixture only. It sends no source code,
credentials, account data, raw prices, or production market snapshots.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from app.research.local_model_client import LocalModelConfig, request_local_specialist_review

base_url = os.environ.get("IMI_LOCAL_MODEL_BASE_URL", "http://172.18.0.1:11434")
model = os.environ.get("IMI_LOCAL_MODEL_NAME", "qwen2.5-coder:3b")
config = LocalModelConfig(base_url=base_url, model=model, timeout_seconds=90, keep_alive="1m")
payload = {
    "contract_version": "imi-specialist-input-v1",
    "snapshot_id": "runner-inference-smoke-non-market-fixture",
    "feature_bundle": {
        "raw_prices_included": False,
        "status": "NON_MARKET_SMOKE_FIXTURE",
    },
    "constraints": {
        "evidence_only": True,
        "no_signal_or_order_output": True,
    },
}
encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
payload["request_sha256"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()

started = time.monotonic()
result = request_local_specialist_review(
    "QUANT_STATISTICIAN",
    payload,
    config=config,
)
elapsed_ms = int((time.monotonic() - started) * 1000)
assert result["provider_id"] == "ollama-local"
assert result["model_id"] == model
assert result["research_only"] is True
assert result["signal_emission_enabled"] is False
assert result["broker_execution_enabled"] is False
assert result["review"]["role"] == "QUANT_STATISTICIAN"
assert result["review"]["assessment"] in {"SUPPORTS", "CHALLENGES", "INSUFFICIENT_EVIDENCE"}

receipt = {
    "status": "PASS",
    "provider_id": result["provider_id"],
    "model_id": result["model_id"],
    "model_version": result["model_version"],
    "assessment": result["review"]["assessment"],
    "latency_ms": elapsed_ms,
    "request_sha256": result["request_sha256"],
    "research_only": result["research_only"],
    "signal_emission_enabled": result["signal_emission_enabled"],
    "broker_execution_enabled": result["broker_execution_enabled"],
    "fixture": "non-market; no raw prices; no source code; no credentials",
}
out = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "imi-preflight" / "qwen-live-inference.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(json.dumps(receipt, sort_keys=True))
