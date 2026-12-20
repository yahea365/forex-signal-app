#!/usr/bin/env python3
"""Auditable external specialist gateway smoke test.

Calls the existing authenticated specialist-panel API with one role. The API
persists validated advisory output in the specialist evidence ledger. This
script never submits orders, changes readiness, promotes a method, or prints
credentials. Requires an existing validated snapshot and configured gateway.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("IMI_API_BASE_URL", "").strip())
    parser.add_argument("--snapshot-id", required=True)
    parser.add_argument("--family", choices=("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"), default="SWING")
    parser.add_argument("--horizon", choices=("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"), default="SWING")
    parser.add_argument("--role", default="ADVERSARIAL_AUDITOR")
    parser.add_argument("--output", default="specialist_connection_audit.json")
    args = parser.parse_args()

    token = os.getenv("IMI_API_TOKEN", "").strip()
    if not args.base_url or not token:
        parser.error("IMI_API_BASE_URL and IMI_API_TOKEN are required; do not put secrets in command arguments")
    if not args.base_url.startswith("https://"):
        parser.error("base URL must use HTTPS")
    url = args.base_url.rstrip("/") + f"/api/research/specialists/panel/{args.snapshot_id}"
    snapshot_request = Request(
        args.base_url.rstrip("/") + f"/api/research/snapshots/{args.snapshot_id}",
        headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
    )
    try:
        with urlopen(snapshot_request, timeout=30) as response:
            snapshot = json.loads(response.read().decode("utf-8"))
        evidence_refs = [{
            "kind": "MARKET_SNAPSHOT",
            "reference": snapshot["snapshot_id"],
            "sha256": snapshot["checksum_sha256"],
        }]
    except (HTTPError, URLError, TimeoutError, ValueError, OSError, KeyError) as exc:
        parser.error("could not retrieve a valid stored snapshot for the connection test: " + type(exc).__name__)
    payload = json.dumps({
        "family": args.family,
        "horizon": args.horizon,
        "evidence_refs": evidence_refs,
        "roles": [args.role.upper()],
    }).encode("utf-8")
    started = time.monotonic()
    record = {
        "audit_type": "EXTERNAL_AI_SPECIALIST_CONNECTION_SMOKE_TEST",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "endpoint": "/api/research/specialists/panel/{snapshot_id}",
        "snapshot_id": args.snapshot_id,
        "role": args.role.upper(),
        "family": args.family,
        "horizon": args.horizon,
        "secret_values_logged": False,
        "trading_or_promotion_authority": "NONE",
    }
    request = Request(url, data=payload, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }, method="POST")
    try:
        with urlopen(request, timeout=90) as response:
            record["http_status"] = response.status
            body = json.loads(response.read().decode("utf-8"))
        record["panel_status"] = body.get("panel_status")
        record["completed"] = body.get("completed", 0)
        record["failed"] = body.get("failed", 0)
        record["provider_model_identity"] = sorted({
            (item.get("provider_id"), item.get("model_id"), item.get("model_version"))
            for item in body.get("items", [])
        })
        record["evidence_ids"] = [item.get("evidence_id") for item in body.get("items", [])]
        record["errors"] = body.get("errors", [])
        record["success"] = body.get("panel_status") == "COMPLETED" and body.get("completed", 0) == 1
    except HTTPError as exc:
        record.update(success=False, http_status=exc.code, error=f"HTTP {exc.code}")
        try:
            record["response_detail"] = exc.read(1000).decode("utf-8", errors="replace")
        except Exception:
            pass
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        record.update(success=False, error=type(exc).__name__ + ": request failed or invalid response")
    record["duration_ms"] = round((time.monotonic() - started) * 1000, 2)
    record["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    with open(args.output, "w", encoding="utf-8") as file:
        json.dump(record, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return 0 if record.get("success") else 1


if __name__ == "__main__":
    raise SystemExit(main())
