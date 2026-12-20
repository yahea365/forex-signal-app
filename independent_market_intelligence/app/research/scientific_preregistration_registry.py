"""Append-only, content-addressed scientific preregistration ledger.

This stores the planned hypothesis and method/data/cost/analysis specification
before the results are submitted. It cannot prove the study was truly
preregistered externally or that provider evidence is authentic.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from uuid import uuid4

CONTRACT_VERSION = "imi-preregistration-v1"
METHOD_BINDING_CONTRACT_VERSION = "imi-invention-method-binding-v1"
REQUIRED_FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}


def canonical_json(value: dict) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("preregistration must be finite canonical JSON") from exc


def fingerprint(value: dict) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


class ScientificPreregistrationRegistry:
    def __init__(self, path: str):
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("""CREATE TABLE IF NOT EXISTS scientific_preregistrations(
                preregistration_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                preregistration_sha256 TEXT NOT NULL UNIQUE,
                method_id TEXT NOT NULL,
                method_sha256 TEXT NOT NULL,
                family TEXT NOT NULL,
                preregistration_json TEXT NOT NULL)""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS scientific_preregistrations_no_update
                BEFORE UPDATE ON scientific_preregistrations
                BEGIN SELECT RAISE(ABORT, 'scientific preregistration ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS scientific_preregistrations_no_delete
                BEFORE DELETE ON scientific_preregistrations
                BEGIN SELECT RAISE(ABORT, 'scientific preregistration ledger is append-only'); END""")

    @staticmethod
    def validate(spec: dict) -> dict:
        if not isinstance(spec, dict):
            raise ValueError("preregistration specification must be an object")
        if spec.get("contract_version") != CONTRACT_VERSION:
            raise ValueError(f"contract_version must be {CONTRACT_VERSION}")
        method_id = spec.get("method_id")
        method_sha = spec.get("method_sha256")
        family = spec.get("family")
        if not isinstance(method_id, str) or not method_id.strip():
            raise ValueError("method_id must be a stable non-empty ID")
        if not isinstance(method_sha, str) or len(method_sha) != 64 or any(
            c not in "0123456789abcdef" for c in method_sha.lower()
        ):
            raise ValueError("method_sha256 must be a 64-character hexadecimal digest")
        method_definition = spec.get("method_definition")
        if not isinstance(method_definition, str) or not method_definition.strip():
            raise ValueError("canonical method_definition text is required in preregistration")
        if len(method_definition.encode("utf-8")) > 1_000_000:
            raise ValueError("method_definition exceeds the one-megabyte contract limit")
        if hashlib.sha256(method_definition.encode("utf-8")).hexdigest() != method_sha.lower():
            raise ValueError("method_sha256 does not match frozen method_definition")
        if family not in REQUIRED_FAMILIES:
            raise ValueError("family must be one of the four research horizons")
        hypothesis = spec.get("hypothesis")
        if not isinstance(hypothesis, str) or not hypothesis.strip() or len(hypothesis) > 2000:
            raise ValueError("a falsifiable, bounded hypothesis is required")
        metrics = spec.get("primary_metric")
        if not isinstance(metrics, str) or not metrics.strip() or len(metrics) > 160:
            raise ValueError("one primary metric must be declared")
        alpha = spec.get("alpha")
        if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0 < alpha < 0.5:
            raise ValueError("alpha must be in (0, 0.5)")
        minimum_n = spec.get("minimum_observations")
        minimum_clusters = spec.get("minimum_independent_clusters")
        if any(isinstance(v, bool) or not isinstance(v, int) or v < 2
               for v in (minimum_n, minimum_clusters)):
            raise ValueError("minimum observations and independent clusters must be integers >= 2")
        looks = spec.get("planned_looks")
        if isinstance(looks, bool) or not isinstance(looks, int) or not 1 <= looks <= 100:
            raise ValueError("planned_looks must be between 1 and 100")
        bootstrap_replicates = spec.get("bootstrap_replicates")
        if isinstance(bootstrap_replicates, bool) or not isinstance(bootstrap_replicates, int) or bootstrap_replicates < 1000:
            raise ValueError("bootstrap_replicates must be preregistered as an integer >= 1000")
        bootstrap_block_length = spec.get("bootstrap_block_length")
        if isinstance(bootstrap_block_length, bool) or not isinstance(bootstrap_block_length, int) or bootstrap_block_length < 2:
            raise ValueError("bootstrap_block_length must be a preregistered integer >= 2")
        bootstrap_seed = spec.get("bootstrap_seed")
        if isinstance(bootstrap_seed, bool) or not isinstance(bootstrap_seed, int):
            raise ValueError("bootstrap_seed must be a preregistered integer for reproducibility")
        costs = spec.get("cost_model")
        cost_keys = {"spread_bps", "commission_bps", "slippage_bps", "swap_bps"}
        if not isinstance(costs, dict) or set(costs) != cost_keys:
            raise ValueError("all four explicit transaction-cost assumptions are required")
        for value in costs.values():
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise ValueError("transaction costs must be finite non-negative numbers")
        if any(not __import__("math").isfinite(float(v)) for v in costs.values()):
            raise ValueError("transaction costs must be finite")
        data = spec.get("data_plan")
        if not isinstance(data, dict) or not all(
            isinstance(data.get(key), str) and data[key].strip()
            for key in ("provider", "license_reference", "dataset_version", "snapshot_policy")
        ):
            raise ValueError("provider, license, dataset version and immutable snapshot policy must be declared")
        split = spec.get("temporal_split")
        if not isinstance(split, dict) or not all(
            isinstance(split.get(key), str) and split[key].strip()
            for key in ("training_window", "purge_gap", "oos_window", "holdout_policy")
        ):
            raise ValueError("training, purge, OOS and holdout policy must be declared")
        if not re.fullmatch(
            r"\s*[1-9]\d*\s*(?:bars?|candles?|observations?)\s*",
            split["purge_gap"],
            flags=re.IGNORECASE,
        ):
            raise ValueError(
                "purge_gap must be a positive integer number of bars, candles or observations"
            )
        invention_id = spec.get("invention_id")
        if invention_id is not None and (
            not isinstance(invention_id, str)
            or not re.fullmatch(r"[0-9a-f]{64}", invention_id)
        ):
            raise ValueError("invention_id must be a lowercase SHA-256 digest when supplied")
        sandbox_assessment_id = spec.get("invention_assessment_id")
        sandbox_evidence_sha256 = spec.get("invention_evidence_sha256")
        if (sandbox_assessment_id is None) != (sandbox_evidence_sha256 is None):
            raise ValueError("invention_assessment_id and invention_evidence_sha256 must be supplied together")
        if sandbox_assessment_id is not None:
            if not isinstance(invention_id, str) or not re.fullmatch(r"[0-9a-f]{64}", invention_id):
                raise ValueError("sandbox assessment linkage requires a registered invention_id")
            if (not isinstance(sandbox_assessment_id, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", sandbox_assessment_id)):
                raise ValueError("invention_assessment_id must be a lowercase SHA-256 digest")
            if (not isinstance(sandbox_evidence_sha256, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", sandbox_evidence_sha256)):
                raise ValueError("invention_evidence_sha256 must be a lowercase SHA-256 digest")
        method_binding = spec.get("invention_method_binding")
        if method_binding is not None:
            required_binding_keys = {
                "contract_version", "invention_id", "method_id", "method_sha256",
                "relation", "mapping_statement", "mapping_sha256", "limitations",
            }
            if not isinstance(method_binding, dict) or set(method_binding) != required_binding_keys:
                raise ValueError("invention_method_binding keys do not match the versioned contract")
            if method_binding.get("contract_version") != METHOD_BINDING_CONTRACT_VERSION:
                raise ValueError(f"invention method binding contract_version must be {METHOD_BINDING_CONTRACT_VERSION}")
            if (method_binding.get("invention_id") != invention_id
                    or method_binding.get("method_id") != method_id
                    or method_binding.get("method_sha256") != method_sha):
                raise ValueError("invention method binding must reference the exact frozen invention and method identities")
            if method_binding.get("relation") not in {
                "DIRECT_IMPLEMENTATION", "FORMALIZATION", "RESEARCH_VARIANT"
            }:
                raise ValueError("invention method binding relation is unsupported")
            mapping = method_binding.get("mapping_statement")
            mapping_digest = method_binding.get("mapping_sha256")
            if (not isinstance(mapping, str) or not mapping.strip()
                    or len(mapping.encode("utf-8")) > 100_000):
                raise ValueError("a bounded method-to-invention mapping statement is required")
            if (not isinstance(mapping_digest, str)
                    or hashlib.sha256(mapping.encode("utf-8")).hexdigest() != mapping_digest):
                raise ValueError("invention method mapping digest does not match its statement")
            limitations = method_binding.get("limitations")
            if (not isinstance(limitations, list) or not limitations
                    or any(not isinstance(item, str) or not item.strip() for item in limitations)):
                raise ValueError("method binding limitations must be explicitly listed")
        if sandbox_assessment_id is not None and method_binding is None:
            raise ValueError("sandbox-linked preregistration requires an explicit invention-to-method binding declaration")
        multiple = spec.get("multiple_testing")
        required_multiple = ("method", "hypothesis_family",
                             "family_preregistration_id",
                             "family_preregistration_sha256",
                             "primary_hypothesis_id")
        if not isinstance(multiple, dict) or not all(
            isinstance(multiple.get(key), str) and multiple[key].strip()
            for key in required_multiple
        ):
            raise ValueError("multiple-testing method, family identity and primary hypothesis must be frozen")
        family_digest = multiple["family_preregistration_sha256"]
        if len(family_digest) != 64 or any(
            char not in "0123456789abcdef" for char in family_digest.lower()
        ):
            raise ValueError("multiple-testing family preregistration digest must be SHA-256")
        if multiple["method"].lower() not in {"holm", "bonferroni", "benjamini-hochberg"}:
            raise ValueError("unsupported preregistered multiple-testing correction")
        return spec

    def append(self, specification: dict) -> dict:
        spec = self.validate(specification)
        encoded = canonical_json(spec)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        record_id = str(uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT INTO scientific_preregistrations VALUES(?,?,?,?,?,?,?)",
                    (record_id, created_at, digest, spec["method_id"],
                     spec["method_sha256"], spec["family"], encoded))
            except sqlite3.IntegrityError as exc:
                raise ValueError("identical preregistration already exists; records are immutable") from exc
        return {"preregistration_id": record_id, "created_at": created_at,
                "preregistration_sha256": digest, "specification": spec,
                "immutable": True, "status": "PREREGISTERED_RESEARCH_ONLY",
                "promotion": "FORBIDDEN", "signal_emission": "DISABLED"}

    def get(self, record_id: str) -> dict | None:
        with sqlite3.connect(self.path) as db:
            row = db.execute("SELECT preregistration_id,created_at,preregistration_sha256,preregistration_json FROM scientific_preregistrations WHERE preregistration_id=?",
                             (record_id,)).fetchone()
        if row is None:
            return None
        try:
            stored_spec = json.loads(row[3])
            actual = fingerprint(stored_spec)
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("stored preregistration schema or JSON integrity failure") from exc
        if actual != row[2]:
            raise RuntimeError("stored preregistration digest integrity failure")
        try:
            spec = self.validate(stored_spec)
        except (TypeError,ValueError) as exc:
            raise RuntimeError("stored preregistration schema integrity failure") from exc
        return {"preregistration_id": row[0], "created_at": row[1],
                "preregistration_sha256": row[2], "specification": spec,
                "immutable": True}

    def list(self, limit: int = 100) -> list[dict]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT preregistration_id,created_at,preregistration_sha256,preregistration_json FROM scientific_preregistrations ORDER BY created_at DESC LIMIT ?",
                              (limit,)).fetchall()
        result = []
        for row in rows:
            try:
                stored_spec = json.loads(row[3])
                actual = fingerprint(stored_spec)
            except (TypeError,ValueError,json.JSONDecodeError) as exc:
                raise RuntimeError("stored preregistration schema or JSON integrity failure") from exc
            if actual != row[2]:
                raise RuntimeError("stored preregistration digest integrity failure")
            try:
                spec = self.validate(stored_spec)
            except (TypeError,ValueError) as exc:
                raise RuntimeError("stored preregistration schema integrity failure") from exc
            result.append({"preregistration_id": row[0], "created_at": row[1],
                           "preregistration_sha256": row[2], "specification": spec,
                           "immutable": True})
        return result
