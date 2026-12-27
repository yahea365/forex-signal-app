"""Non-sensitive smoke test for the keyless OVHcloud AI inference endpoint.

Sends only a generic test prompt. It does not send market data, credentials,
user information, or trading instructions. Uses Python stdlib only. The
append-only JSONL receipt is a CI connectivity evidence artifact, not a claim
that the live IMI application evidence database was updated.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

URL = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions"
MODEL = "gpt-oss-20b"
REQUIRED_KEYS = {"assessment", "findings", "dissent", "assumptions", "abstain_reason"}


def _write_receipt(receipt: dict) -> str:
    path = Path(os.getenv("IMI_EXTERNAL_AI_RECEIPT_PATH", "test-results/external_ai_evidence_ledger.jsonl"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n")
    return str(path)


def main() -> int:
    if (
        os.getenv("IMI_EXTERNAL_AI_SMOKE_APPROVED", "false").strip().lower() != "true"
        or os.getenv("IMI_EXTERNAL_AI_COST_APPROVED", "false").strip().lower() != "true"
    ):
        receipt = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "provider_id": "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS",
            "model_id": MODEL,
            "endpoint_host": "oai.endpoints.kepler.ai.cloud.ovh.net",
            "auth_mode": "NONE",
            "payload_scope": "NONE",
            "market_data_sent": False,
            "user_data_sent": False,
            "trading_instruction_sent": False,
            "status": "SKIPPED_NO_EXPLICIT_APPROVAL",
            "http_response_received": False,
            "response_contract_valid": False,
        }
        path = _write_receipt(receipt)
        print(f"IMI_EXTERNAL_AI_SMOKE status=SKIPPED_NO_EXPLICIT_APPROVAL receipt_path={path}")
        return 0

    payload = {
        "model": MODEL,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Return only a JSON object with exactly these keys: "
                    "assessment, findings, dissent, assumptions, abstain_reason. "
                    "assessment must be ABSTAIN. findings, dissent, assumptions "
                    "must be arrays of strings. abstain_reason must be a string."
                ),
            },
            {"role": "user", "content": "This is a connectivity and JSON-contract test only."},
        ],
    }
    started = time.monotonic()
    generated_at = datetime.now(timezone.utc).isoformat()
    receipt = {
        "generated_at": generated_at,
        "provider_id": "OVHCLOUD_AI_ENDPOINTS_ANONYMOUS",
        "model_id": MODEL,
        "endpoint_host": "oai.endpoints.kepler.ai.cloud.ovh.net",
        "auth_mode": "NONE",
        "payload_scope": "GENERIC_CONNECTIVITY_TEST_ONLY",
        "market_data_sent": False,
        "user_data_sent": False,
        "trading_instruction_sent": False,
    }
    try:
        request = Request(
            URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            method="POST",
        )
        raw_body = None
        response_headers = {}
        for attempt in range(3):
            try:
                with urlopen(request, timeout=30) as response:
                    raw_body = response.read()
                    response_headers = dict(response.headers.items())
                break
            except HTTPError as exc:
                if exc.code != 429 or attempt == 2:
                    raise
                retry_after = exc.headers.get("Retry-After", "")
                try:
                    delay = max(5, min(30, int(retry_after)))
                except (TypeError, ValueError):
                    delay = 5 * (attempt + 1)
                time.sleep(delay)
        if raw_body is None:
            raise RuntimeError("anonymous AI endpoint did not return a response after rate-limit retries")
        body = json.loads(raw_body.decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        result = json.loads(content)
        if not isinstance(result, dict) or set(result) != REQUIRED_KEYS:
            raise ValueError("model JSON response did not match the specialist contract")
        if result["assessment"] != "ABSTAIN":
            raise ValueError("smoke-test model did not honor the mandatory ABSTAIN instruction")
        for key in ("findings", "dissent", "assumptions"):
            if not isinstance(result[key], list) or any(not isinstance(x, str) for x in result[key]):
                raise ValueError(f"{key} must be a string array")
        if not isinstance(result["abstain_reason"], str) or not result["abstain_reason"].strip():
            raise ValueError("abstain_reason must be non-empty text")
        request_id = next((response_headers.get(key) for key in
                           ("x-request-id", "request-id", "x-correlation-id")
                           if response_headers.get(key)), None)
        receipt.update({
            "status": "OK",
            "http_response_received": True,
            "request_id": request_id,
            "response_sha256": hashlib.sha256(raw_body).hexdigest(),
            "response_contract_valid": True,
            "assessment": result["assessment"],
            "latency_ms": int((time.monotonic() - started) * 1000),
        })
        path = _write_receipt(receipt)
        print(
            "IMI_EXTERNAL_AI_SMOKE status=OK provider=OVHCLOUD_AI_ENDPOINTS_ANONYMOUS "
            f"model={MODEL} latency_ms={receipt['latency_ms']} "
            f"request_id_present={bool(request_id)} response_sha256={receipt['response_sha256']} "
            f"receipt_path={path} auth=NONE data_sent=GENERIC_TEST_ONLY assessment=ABSTAIN"
        )
        return 0
    except Exception as exc:
        receipt.update({
            "status": "UNAVAILABLE",
            "http_response_received": False,
            "response_contract_valid": False,
            "error_type": type(exc).__name__,
            "error_detail": str(exc)[:180],
            "latency_ms": int((time.monotonic() - started) * 1000),
        })
        path = _write_receipt(receipt)
        # Never print request headers, tokens, prompts, or raw provider response.
        print(
            "IMI_EXTERNAL_AI_SMOKE status=UNAVAILABLE "
            f"error_type={type(exc).__name__} receipt_path={path}"
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
