"""Non-sensitive smoke test for the keyless OVHcloud AI inference endpoint.

Sends only a generic test prompt. It does not send market data, credentials,
user information, or trading instructions.
"""
from __future__ import annotations

import json
import time
import httpx

URL = "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1/chat/completions"
MODEL = "gpt-oss-20b"


def main() -> int:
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
    try:
        with httpx.Client(timeout=30.0, follow_redirects=False) as client:
            response = client.post(
                URL,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
                json=payload,
            )
            response.raise_for_status()
            body = response.json()
        content = body["choices"][0]["message"]["content"]
        result = json.loads(content)
        required = {"assessment", "findings", "dissent", "assumptions", "abstain_reason"}
        if not isinstance(result, dict) or set(result) != required:
            raise ValueError("model JSON response did not match the specialist contract")
        if result["assessment"] != "ABSTAIN":
            raise ValueError("smoke-test model did not honor the mandatory ABSTAIN instruction")
        for key in ("findings", "dissent", "assumptions"):
            if not isinstance(result[key], list) or any(not isinstance(x, str) for x in result[key]):
                raise ValueError(f"{key} must be a string array")
        if not isinstance(result["abstain_reason"], str) or not result["abstain_reason"].strip():
            raise ValueError("abstain_reason must be non-empty text")
        print(
            "IMI_EXTERNAL_AI_SMOKE status=OK provider=OVHCLOUD_AI_ENDPOINTS_ANONYMOUS "
            f"model={MODEL} latency_ms={int((time.monotonic()-started)*1000)} "
            "auth=NONE data_sent=GENERIC_TEST_ONLY assessment=ABSTAIN"
        )
        return 0
    except Exception as exc:
        print(
            "IMI_EXTERNAL_AI_SMOKE status=UNAVAILABLE "
            f"error_type={type(exc).__name__} detail={str(exc)[:180]}"
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
