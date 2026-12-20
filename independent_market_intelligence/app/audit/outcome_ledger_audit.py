"""Nightly descriptive audit of every preregistered candidate and resolved outcome.

This report deliberately includes retained/rejected/abstained candidates. It is
not a strategy approval, a probability estimate, or a profitability guarantee.
"""
from __future__ import annotations

from collections import defaultdict
from statistics import median
from typing import Any


FAMILIES = ("SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT")


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    import math
    result = float(value)
    return result if math.isfinite(result) else None


def _metrics(items: list[dict[str, Any]]) -> dict[str, Any]:
    directional = [
        item for item in items
        if item.get("prediction_direction") in {"BUY", "SELL"}
        and _number(item.get("net_return_bps")) is not None
    ]
    nets = [float(item["net_return_bps"]) for item in directional]
    accuracies = [item["direction_correct"] for item in directional
                  if isinstance(item.get("direction_correct"), bool)]
    return {
        "candidates": len(items),
        "resolved_directional": len(directional),
        "pending": sum(item.get("outcome_status") == "PENDING" for item in items),
        "abstentions": sum(item.get("prediction_direction") == "ABSTAIN" for item in items),
        "net_winners": sum(value > 0 for value in nets),
        "net_losers": sum(value < 0 for value in nets),
        "net_breakeven": sum(value == 0 for value in nets),
        "net_positive_rate": (sum(value > 0 for value in nets) / len(nets)) if nets else None,
        "observed_net_win_rate": (sum(value > 0 for value in nets) / len(nets)) if nets else None,
        "directional_accuracy": (sum(accuracies) / len(accuracies)) if accuracies else None,
        "net_expectancy_bps": (sum(nets) / len(nets)) if nets else None,
        "median_net_return_bps": median(nets) if nets else None,
        "evidence_status": "DESCRIPTIVE_ONLY",
    }


def build_outcome_ledger_audit(ledger: Any) -> dict[str, Any]:
    """Summarize append-only candidate/outcome events, failing closed on corruption."""
    integrity = ledger.verify()
    if not isinstance(integrity, dict) or integrity.get("valid") is not True:
        raise RuntimeError("outcome ledger integrity verification failed")
    events = ledger.all_events()
    candidates: dict[str, dict[str, Any]] = {}
    outcomes: dict[str, dict[str, Any]] = {}
    for event in events:
        payload = event.get("payload")
        if not isinstance(payload, dict):
            raise RuntimeError("outcome ledger contains a malformed event payload")
        candidate_id = event.get("candidate_id")
        if not isinstance(candidate_id, str) or not candidate_id:
            raise RuntimeError("outcome ledger contains a missing candidate identity")
        if event.get("event_type") == "CANDIDATE_REGISTERED":
            if candidate_id in candidates:
                raise RuntimeError("outcome ledger contains duplicate candidate registration")
            candidates[candidate_id] = payload
        elif event.get("event_type") == "OUTCOME_RESOLVED":
            if candidate_id in outcomes:
                raise RuntimeError("outcome ledger contains duplicate outcome resolution")
            outcomes[candidate_id] = payload
        else:
            raise RuntimeError("outcome ledger contains an unsupported event type")

    rows: list[dict[str, Any]] = []
    for candidate_id, candidate in candidates.items():
        outcome = outcomes.get(candidate_id)
        prediction = candidate.get("prediction") or {}
        context = candidate.get("market_context") or {}
        manager_evidence = candidate.get("family_manager_evidence") or {}
        if not isinstance(prediction, dict):
            prediction = {}
        if not isinstance(context, dict):
            context = {}
        if not isinstance(manager_evidence, dict):
            manager_evidence = {}
        direction = prediction.get("direction")
        if direction not in {"BUY", "SELL", "ABSTAIN"}:
            direction = "UNKNOWN"
        row = {
            "candidate_id": candidate_id,
            "created_at": candidate.get("decision_time"),
            "family": candidate.get("family", "UNKNOWN"),
            "symbol": candidate.get("symbol", "UNKNOWN"),
            "session": context.get("session", "UNKNOWN"),
            "regime": context.get("regime", "UNKNOWN"),
            "event_context": context.get("event_context", "UNKNOWN"),
            "event_type": context.get("event_type", "UNKNOWN"),
            "tool_id": candidate.get("tool_id") or candidate.get("scanner_version")
                or candidate.get("engine_version", "UNKNOWN"),
            "engine_version": candidate.get("engine_version", "UNKNOWN"),
            "scanner_version": candidate.get("scanner_version", "UNKNOWN"),
            "policy_version": candidate.get("policy_version", "UNKNOWN"),
            "tool_ids": (
                manager_evidence.get("tool_ids", candidate.get("tool_ids", []))
                if isinstance(manager_evidence.get("tool_ids", candidate.get("tool_ids", [])), list)
                else []
            ),
            "prediction_direction": direction,
            "outcome_status": (
                outcome.get("status", "RESOLVED") if outcome else "PENDING"
            ),
            "net_return_bps": _number(outcome.get("net_return_bps")) if outcome else None,
            "direction_correct": outcome.get("direction_correct") if outcome else None,
            "decision_disposition": candidate.get("decision_disposition")
                or candidate.get("selection_status")
                or candidate.get("scientific_status", "UNCLASSIFIED"),
        }
        rows.append(row)

    per_family = {}
    for family in FAMILIES:
        selected = [item for item in rows if item["family"] == family]
        per_family[family] = _metrics(selected)

    segments: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    tool_segments: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for item in rows:
        key = (item["family"], item["symbol"], item["session"], item["regime"],
               item["event_context"], item["event_type"])
        segments[key].append(item)
        tool_segments[key + (item["tool_id"],)].append(item)

    def render(groups: dict[tuple[str, ...], list[dict[str, Any]]], with_tool: bool = False):
        result = []
        for key, items in sorted(groups.items()):
            record = {
                "family": key[0], "symbol": key[1], "session": key[2],
                "regime": key[3], "event_context": key[4], "event_type": key[5],
                **_metrics(items),
            }
            if with_tool:
                record["tool_id"] = key[6]
                record["engine_versions"] = sorted({
                    str(item["engine_version"]) for item in items
                })
                record["scanner_versions"] = sorted({
                    str(item["scanner_version"]) for item in items
                })
                record["policy_versions"] = sorted({
                    str(item["policy_version"]) for item in items
                })
                record["registered_tool_ids"] = sorted({
                    str(tool_id) for item in items for tool_id in item["tool_ids"]
                    if isinstance(tool_id, str) and tool_id
                })
            result.append(record)
        return result

    unresolved = len(candidates) - len(outcomes)
    return {
        "audit_id": "IMI-CANDIDATE-OUTCOME-AUDIT-001",
        "ledger_integrity": integrity,
        "registered_candidates": len(candidates),
        "resolved_outcomes": len(outcomes),
        "pending_candidates": unresolved,
        "orphan_outcomes": sorted(set(outcomes) - set(candidates)),
        "per_family": per_family,
        "observations": rows,
        "symbol_session_regime_event_segments": render(segments),
        "tool_attribution": render(tool_segments, with_tool=True),
        "decision_dispositions": _count_dispositions(rows),
        "metric_semantics": {
            "net_positive_rate": "Share of resolved directional candidates with net_return_bps > 0 after recorded costs.",
            "directional_accuracy": "Share of resolved directional outcomes whose direction_correct is true; may differ from net profitability.",
            "net_expectancy_bps": "Arithmetic mean net return across resolved directional candidates.",
            "small_samples": "Always descriptive; no confidence or approval claim is implied.",
        },
        "status": "DESCRIPTIVE_CANDIDATE_AND_OUTCOME_AUDIT",
        "promotion": "DISABLED",
        "trading": "DISABLED",
    }


def _count_dispositions(rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in rows:
        key = str(item.get("decision_disposition") or "UNCLASSIFIED")
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))
