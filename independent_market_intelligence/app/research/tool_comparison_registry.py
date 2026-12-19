"""Immutable one-shot tool-comparison protocol over a stored OOS market snapshot."""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.research.market_feature_extractor import build_feature_timeline
from app.research.walk_forward_replay import replay_tool_specs, _validate_spec


_COST_KEYS = ("commission_bps", "slippage_bps", "swap_bps")


class ToolComparisonRegistry:
    """Freeze candidate/incumbent specs, OOS boundary, costs and snapshot before evaluation."""

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS tool_comparisons(
                comparison_id TEXT PRIMARY KEY, registered_at TEXT NOT NULL,
                config_sha256 TEXT NOT NULL, protocol_json TEXT NOT NULL,
                result_json TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_tool_comparisons_registered ON tool_comparisons(registered_at)")

    @staticmethod
    def _finite(value, name):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError(f"{name} must be finite numeric")
        value = float(value)
        if value < 0 or value > 100:
            raise ValueError(f"{name} must be between 0 and 100 bps")
        return value

    @staticmethod
    def _snapshot_source_allowed(snapshot):
        source = str(snapshot.get("source") or "").strip().lower()
        if not source or any(token in source for token in ("synthetic", "fixture", "test-", "demo")):
            raise ValueError("synthetic, fixture, test and demo snapshots cannot be registered for OOS evaluation")

    def _make_observations(self, protocol, snapshot, dxy_snapshot=None):
        if snapshot.get("snapshot_id") != protocol["snapshot_id"]:
            raise ValueError("snapshot ID does not match the frozen comparison protocol")
        if snapshot.get("checksum_sha256") != protocol["snapshot_checksum_sha256"]:
            raise ValueError("snapshot checksum does not match the frozen comparison protocol")
        if protocol["dxy_snapshot_id"]:
            if not isinstance(dxy_snapshot, dict):
                raise ValueError("the preregistered DXY snapshot is required")
            if dxy_snapshot.get("snapshot_id") != protocol["dxy_snapshot_id"] or dxy_snapshot.get("checksum_sha256") != protocol["dxy_checksum_sha256"]:
                raise ValueError("DXY snapshot checksum does not match the frozen comparison protocol")
        elif dxy_snapshot is not None:
            raise ValueError("an unregistered DXY snapshot cannot be added after preregistration")
        timeline = build_feature_timeline(
            snapshot["candles"],
            dxy_candles=dxy_snapshot["candles"] if dxy_snapshot else None,
            spread_by_timestamp=protocol["spread_by_timestamp"],
            timeframe=protocol["timeframe"],
            timestamp_semantics=protocol["timestamp_semantics"],
        )
        candles = snapshot["candles"]
        horizon = protocol["horizon_bars"]
        raw_rows = []
        # The fixed OOS boundary is frozen at registration. Signals are formed at
        # candle close, entered at the next candle open, and exited at the horizon close.
        for index in range(protocol["oos_start_index"], len(candles) - horizon, horizon + 1):
            if timeline[index]["session"] != protocol["session"]:
                continue
            entry = float(candles[index + 1]["open"])
            exit_price = float(candles[index + horizon]["close"])
            realized_bps = (exit_price / entry - 1.0) * 10000.0
            spread = timeline[index + 1]["features"]["SPREAD_BPS"]
            if spread is None:
                raise ValueError(
                    f"historical spread is missing at entry candle {index + 1}; no spread may be inferred from OHLC"
                )
            raw_rows.append({
                "event_id": f"{protocol['snapshot_id']}:{index}:H{horizon}",
                "is_oos": True,
                "issued_at": timeline[index]["timestamp"],
                "resolved_at": timeline[index + horizon]["timestamp"],
                "features": timeline[index]["features"],
                "realized_return_bps": realized_bps,
                "spread_bps": float(spread),
                "commission_bps": protocol["costs_bps"]["commission_bps"],
                "slippage_bps": protocol["costs_bps"]["slippage_bps"],
                "swap_bps": protocol["costs_bps"]["swap_bps"],
            })
        if len(raw_rows) < 100:
            raise ValueError(f"fixed OOS segment yields only {len(raw_rows)} session-matched cases; at least 100 are required")
        folds = protocol["fold_count"]
        for index, row in enumerate(raw_rows):
            fold = min((index * folds) // len(raw_rows), folds - 1)
            row["fold_id"] = f"OOS-FOLD-{fold + 1}"
        return raw_rows, timeline

    def register(self, record: dict, snapshot: dict, dxy_snapshot: dict | None = None):
        if not isinstance(record, dict) or not isinstance(snapshot, dict):
            raise ValueError("comparison record and stored snapshot are required")
        self._snapshot_source_allowed(snapshot)
        if record.get("source_license_review_status") != "APPROVED_BY_OPERATOR":
            raise ValueError("source_license_review_status must be APPROVED_BY_OPERATOR before research registration")
        source_license_reference = record.get("source_license_reference")
        if not isinstance(source_license_reference, str) or len(source_license_reference.strip()) < 8:
            raise ValueError("source_license_reference is required for operator-reviewed source approval")
        required_snapshot = ("snapshot_id", "checksum_sha256", "symbol", "timeframe", "source", "source_timestamp")
        if any(not snapshot.get(key) for key in required_snapshot):
            raise ValueError("snapshot checksum and complete provenance are required")
        candidate = record.get("candidate_spec")
        incumbent = record.get("incumbent_spec")
        _validate_spec(candidate, "candidate_spec")
        _validate_spec(incumbent, "incumbent_spec")
        if candidate["tool_id"] == incumbent["tool_id"]:
            raise ValueError("candidate and incumbent tool IDs must differ")
        if candidate.get("family") != incumbent.get("family") or candidate.get("session") != incumbent.get("session"):
            raise ValueError("candidate and incumbent must belong to the same family and session")
        if str(record.get("snapshot_id") or "") != snapshot["snapshot_id"]:
            raise ValueError("record snapshot_id must match the immutable stored snapshot")
        if str(candidate.get("session")) not in {"ASIA", "LONDON", "NEW_YORK", "LONDON_NEW_YORK_OVERLAP", "ROLLOVER_OR_QUIET"}:
            raise ValueError("candidate session is unsupported")
        timeframe = str(snapshot["timeframe"]).upper()
        timestamp_semantics = record.get("timestamp_semantics")
        if timestamp_semantics not in {"BAR_OPEN", "BAR_CLOSE"}:
            raise ValueError("timestamp_semantics must be explicitly BAR_OPEN or BAR_CLOSE")
        if type(record.get("oos_start_index")) is not int or record["oos_start_index"] < 30:
            raise ValueError("oos_start_index must be an integer >= 30")
        if type(record.get("horizon_bars")) is not int or not 1 <= record["horizon_bars"] <= 100:
            raise ValueError("horizon_bars must be an integer from 1 to 100")
        if type(record.get("fold_count", 3)) is not int or not 2 <= record.get("fold_count", 3) <= 8:
            raise ValueError("fold_count must be an integer from 2 to 8")
        attestation = record.get("oos_attestation")
        if not isinstance(attestation, str) or len(attestation.strip()) < 40 or len(attestation) > 2000:
            raise ValueError("oos_attestation must explicitly attest that this locked segment was untouched during candidate development")
        costs = {}
        for key in _COST_KEYS:
            costs[key] = self._finite(record.get(key), key)
        dxy_id = record.get("dxy_snapshot_id")
        if dxy_id:
            if not isinstance(dxy_snapshot, dict) or dxy_snapshot.get("snapshot_id") != dxy_id:
                raise ValueError("dxy_snapshot_id must identify the supplied stored DXY snapshot")
            if str(dxy_snapshot.get("symbol", "")).upper() not in {"DXY", "USDX"}:
                raise ValueError("DXY context snapshot must have symbol DXY or USDX")
            if str(dxy_snapshot.get("timeframe", "")).upper() != timeframe:
                raise ValueError("DXY timeframe must match the traded-pair snapshot")
            if record.get("dxy_license_review_status") != "APPROVED_BY_OPERATOR":
                raise ValueError("dxy_license_review_status must be APPROVED_BY_OPERATOR when DXY is used")
            if not isinstance(record.get("dxy_license_reference"), str) or len(record["dxy_license_reference"].strip()) < 8:
                raise ValueError("dxy_license_reference is required when DXY is used")
        elif dxy_snapshot is not None:
            raise ValueError("DXY snapshot supplied without dxy_snapshot_id")
        spreads = record.get("spread_by_timestamp")
        spread_source = record.get("spread_source")
        spread_snapshot_id = record.get("spread_snapshot_id")
        if spreads is not None:
            if not isinstance(spreads, dict):
                raise ValueError("spread_by_timestamp must be an object")
            if not isinstance(spread_source, str) or not spread_source.strip() or not isinstance(spread_snapshot_id, str) or not spread_snapshot_id.strip():
                raise ValueError("spread_source and spread_snapshot_id are required for an external spread series")
            if record.get("spread_license_review_status") != "APPROVED_BY_OPERATOR":
                raise ValueError("spread_license_review_status must be APPROVED_BY_OPERATOR for an external spread series")
            if not isinstance(record.get("spread_license_reference"), str) or len(record["spread_license_reference"].strip()) < 8:
                raise ValueError("spread_license_reference is required for an external spread series")
        protocol = {
            "comparison_id": str(record.get("comparison_id") or uuid4()),
            "registered_at": datetime.now(timezone.utc).isoformat(),
            "candidate_spec": candidate,
            "incumbent_spec": incumbent,
            "snapshot_id": snapshot["snapshot_id"],
            "snapshot_checksum_sha256": snapshot["checksum_sha256"],
            "symbol": str(snapshot["symbol"]).upper(),
            "timeframe": timeframe,
            "source": snapshot["source"],
            "source_timestamp": snapshot["source_timestamp"],
            "source_license_review_status": "APPROVED_BY_OPERATOR",
            "source_license_reference": source_license_reference.strip(),
            "dxy_snapshot_id": dxy_id or None,
            "dxy_checksum_sha256": dxy_snapshot.get("checksum_sha256") if dxy_snapshot else None,
            "dxy_license_review_status": record.get("dxy_license_review_status") if dxy_snapshot else None,
            "dxy_license_reference": str(record.get("dxy_license_reference") or "").strip() if dxy_snapshot else None,
            "session": candidate["session"],
            "timestamp_semantics": timestamp_semantics,
            "oos_start_index": record["oos_start_index"],
            "horizon_bars": record["horizon_bars"],
            "fold_count": record.get("fold_count", 3),
            "costs_bps": costs,
            "spread_by_timestamp": spreads,
            "spread_metadata": ({"source": spread_source.strip(), "snapshot_id": spread_snapshot_id.strip(),
                                 "license_review_status": "APPROVED_BY_OPERATOR",
                                 "license_reference": record["spread_license_reference"].strip(),
                                 "verification": "CALLER_SUPPLIED_NOT_INDEPENDENTLY_AUTHENTICATED"} if spreads is not None else
                                {"source": "CANDLE_ATTACHED_SPREAD", "verification": "SOURCE_DEPENDENT"}),
            "oos_attestation": attestation.strip(),
            "evaluation_policy": "ONE_SHOT_LOCKED_OOS_ONLY",
            "promotion": "DISABLED",
        }
        try:
            canonical = json.dumps(protocol, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("comparison protocol must be finite JSON-compatible data") from exc
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        # Validate sample sufficiency and cost coverage before freezing the protocol.
        preview, _ = self._make_observations(protocol, snapshot, dxy_snapshot)
        with sqlite3.connect(self.path) as db:
            existing = db.execute("SELECT config_sha256 FROM tool_comparisons WHERE comparison_id=?",
                                  (protocol["comparison_id"],)).fetchone()
            if existing:
                if existing[0] != digest:
                    raise ValueError("comparison_id already exists with different frozen configuration")
                return {"comparison_id": protocol["comparison_id"], "config_sha256": digest,
                        "oos_cases": len(preview), "status": "ALREADY_REGISTERED"}
            db.execute("INSERT INTO tool_comparisons VALUES(?,?,?,?,NULL)",
                       (protocol["comparison_id"], protocol["registered_at"], digest, canonical))
        return {"comparison_id": protocol["comparison_id"], "config_sha256": digest,
                "oos_cases": len(preview), "status": "PREREGISTERED_ONE_SHOT"}

    def get(self, comparison_id: str):
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT protocol_json,result_json,config_sha256 FROM tool_comparisons WHERE comparison_id=?",
                             (comparison_id,)).fetchone()
        if not row:
            return None
        protocol = json.loads(row[0])
        actual = hashlib.sha256(json.dumps(protocol, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()
        if actual != row[2]:
            raise RuntimeError("stored comparison protocol checksum verification failed")
        return protocol, json.loads(row[1]) if row[1] else None

    def evaluate_once(self, comparison_id: str, snapshot: dict, dxy_snapshot: dict | None = None):
        found = self.get(comparison_id)
        if not found:
            raise KeyError("tool comparison protocol not found")
        protocol, existing = found
        if existing:
            return {**existing, "evaluation_record_status": "ALREADY_EVALUATED_IMMUTABLE"}
        observations, timeline = self._make_observations(protocol, snapshot, dxy_snapshot)
        result = replay_tool_specs({
            "candidate_spec": protocol["candidate_spec"],
            "incumbent_spec": protocol["incumbent_spec"],
            "preregistration_id": protocol["comparison_id"],
            "data_snapshot_id": protocol["snapshot_id"],
            "observations": observations,
        })
        result["comparison_protocol"] = {
            "comparison_id": comparison_id,
            "config_sha256": hashlib.sha256(json.dumps(protocol, sort_keys=True,
                separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest(),
            "registered_at": protocol["registered_at"],
            "snapshot_id": protocol["snapshot_id"],
            "snapshot_checksum_sha256": protocol["snapshot_checksum_sha256"],
            "symbol": protocol["symbol"],
            "timeframe": protocol["timeframe"],
            "source": protocol["source"],
            "session": protocol["session"],
            "family": protocol["candidate_spec"]["family"],
            "candidate_tool_id": protocol["candidate_spec"]["tool_id"],
            "incumbent_tool_id": protocol["incumbent_spec"]["tool_id"],
            "dxy_snapshot_id": protocol["dxy_snapshot_id"],
            "dxy_checksum_sha256": protocol["dxy_checksum_sha256"],
            "timestamp_semantics": protocol["timestamp_semantics"],
            "oos_start_index": protocol["oos_start_index"],
            "horizon_bars": protocol["horizon_bars"],
            "fold_count": protocol["fold_count"],
            "costs_bps": protocol["costs_bps"],
            "spread_metadata": protocol["spread_metadata"],
            "oos_attestation": protocol["oos_attestation"],
            "feature_rows": len(timeline),
            "selected_oos_cases": len(observations),
            "final_holdout_evaluated_once": True,
            "data_source_authentication": "NOT_PERFORMED",
            "source_license_review": "OPERATOR_ATTESTED_NOT_INDEPENDENTLY_VERIFIED",
            "fill_authentication": "CANDLE_PROXY_NEXT_OPEN_TO_HORIZON_CLOSE",
            "multiple_testing_correction": "NOT_APPLIED; REGISTER THE COMPLETE HYPOTHESIS FAMILY FOR HOLM REVIEW",
        }
        result["evaluation_record_status"] = "EVALUATED_AND_LOCKED"
        serialized = json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
        with sqlite3.connect(self.path) as db:
            cursor = db.execute("UPDATE tool_comparisons SET result_json=? WHERE comparison_id=? AND result_json IS NULL",
                                (serialized, comparison_id))
            if cursor.rowcount == 0:
                row = db.execute("SELECT result_json FROM tool_comparisons WHERE comparison_id=?",
                                 (comparison_id,)).fetchone()
                return json.loads(row[0])
        return result

    def list(self, limit=100):
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT protocol_json,result_json FROM tool_comparisons ORDER BY registered_at DESC LIMIT ?",
                              (min(max(int(limit), 1), 500),)).fetchall()
        return [{"protocol": json.loads(row[0]), "result": json.loads(row[1]) if row[1] else None}
                for row in rows]
