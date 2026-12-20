import math
import json
import hashlib
import pytest
from app.research.sandbox import DSL_VERSION, execute_sandbox, validate_program


def snapshot(n=240):
    candles=[]
    price=1.1
    for i in range(n):
        # Smooth upward drift with small deterministic oscillation.
        close=price*(1.0008 if i % 3 else 1.0002)
        candles.append({"timestamp":f"2026-01-{1+i//288:02d}T{(i%288)//12:02d}:{(i%12)*5:02d}:00Z",
                        "open":price,"high":max(price,close)*1.0002,
                        "low":min(price,close)*0.9998,"close":close})
        price=close
    data={"snapshot_id":"snap-001","symbol":"EURUSD","timeframe":"M5",
          "source":"licensed-provider","source_timestamp":"2026-01-02T23:59:00+00:00",
          "source_license_ref":"lic-001","provider_dataset_id":"dataset-001",
          "candles":candles}
    canonical=json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    data["checksum_sha256"]=hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return data


def program(**updates):
    result={"dsl_version":DSL_VERSION,"operator":"momentum_threshold",
            "window":5,"threshold_bps":1.0,"hold_bars":2,
            "train_fraction":0.6,
            "costs_bps":{"spread":0.2,"commission":0.1,"slippage":0.2,"swap":0.0}}
    result.update(updates)
    return result


def test_sandbox_executes_allowlisted_program_on_purged_chronological_folds():
    result=execute_sandbox(snapshot(),program(), "b"*64)
    assert result["status"]=="SANDBOX_EXECUTED_RESEARCH_ONLY"
    assert result["trade_count"] > 0
    assert result["fold_count"] == 3
    assert len(result["fold_summaries"]) == 3
    assert {trade["fold"] for trade in result["trades"]}.issubset({1,2,3})
    for trade in result["trades"]:
        fold=result["fold_summaries"][trade["fold"]-1]
        assert fold["start_timestamp"] <= trade["entry_timestamp"] <= fold["end_timestamp"]
        assert fold["start_timestamp"] <= trade["exit_timestamp"] <= fold["end_timestamp"]
    assert result["oos_start_timestamp"] > snapshot()["candles"][0]["timestamp"]
    assert all(t["entry_timestamp"] < t["exit_timestamp"] for t in result["trades"])
    assert result["promotion"]=="FORBIDDEN"
    assert result["signal_emission"]=="DISABLED"
    assert result["persistence"]=="NONE_RAW_TRADES_NOT_STORED"


@pytest.mark.parametrize("bad", [
    {"operator":"python_exec"},
    {"dsl_version":"v999"},
    {"window":True},
    {"threshold_bps":float("nan")},
    {"costs_bps":{"spread":-1}},
    {"folds":1},
    {"folds":9},
    {"unexpected":"value"},
])
def test_sandbox_rejects_unsupported_or_unsafe_programs(bad):
    candidate=program(); candidate.update(bad)
    with pytest.raises(ValueError):
        validate_program(candidate)


def test_sandbox_rejects_missing_provenance_and_bad_ohlc():
    data=snapshot()
    data["source_license_ref"]=""
    normalized={k:v for k,v in data.items() if k!="checksum_sha256"}
    data["checksum_sha256"]=hashlib.sha256(json.dumps(normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError,match="provenance"):
        execute_sandbox(data,program(),"b"*64)
    data=snapshot()
    data["candles"][10]["low"]=2.0
    normalized={k:v for k,v in data.items() if k!="checksum_sha256"}
    data["checksum_sha256"]=hashlib.sha256(json.dumps(normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    with pytest.raises(ValueError,match="inconsistent OHLC"):
        execute_sandbox(data,program(),"b"*64)


def test_sandbox_rejects_non_monotonic_time_and_missing_checksum():
    data=snapshot()
    data["candles"][20]["timestamp"]=data["candles"][19]["timestamp"]
    with pytest.raises(ValueError,match="strictly increasing"):
        execute_sandbox(data,program(),"b"*64)
    data=snapshot(); data["checksum_sha256"]=""
    with pytest.raises(ValueError,match="provenance and checksum"):
        execute_sandbox(data,program(),"b"*64)


def test_range_breakout_operator_is_supported():
    result=execute_sandbox(snapshot(),program(operator="range_breakout",threshold_bps=0.1),"b"*64)
    assert result["operator"]=="range_breakout"
    assert result["status"]=="SANDBOX_EXECUTED_RESEARCH_ONLY"



def test_sandbox_api_requires_registered_invention_and_stored_snapshot(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app import main
    from app.research.invention import generate_inventions

    specification=next(
        item for item in generate_inventions("SCALP",limit=32)
        if item["name"]=="bounded_momentum_baseline"
    )
    invention_id=specification["invention_id"]

    class FakeInventions:
        def list(self, limit=500):
            return [{"invention_id":invention_id,"family":"SCALP","specification":specification}]
        def get(self, requested_id):
            if requested_id != invention_id:
                return None
            return {"invention_id":invention_id,"family":"SCALP","specification":specification}

    class FakeSnapshots:
        def get(self, snapshot_id):
            data=snapshot()
            data["snapshot_id"]=snapshot_id
            normalized={k:v for k,v in data.items() if k!="checksum_sha256"}
            data["checksum_sha256"]=hashlib.sha256(json.dumps(normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
            return data

    from app.research.invention_evaluation_registry import InventionEvaluationRegistry
    ledger=InventionEvaluationRegistry(str(tmp_path / "invention-assessments.sqlite"))
    monkeypatch.setattr(main,"INVENTIONS",FakeInventions())
    monkeypatch.setattr(main,"SNAPSHOTS",FakeSnapshots())
    monkeypatch.setattr(main,"INVENTION_ASSESSMENTS",ledger)
    from app.research.sandbox_run_registry import SandboxRunRegistry
    run_ledger=SandboxRunRegistry(str(tmp_path / "sandbox-runs.sqlite"))
    monkeypatch.setattr(main,"SANDBOX_RUNS",run_ledger)
    client=TestClient(main.app)
    response=client.post("/api/research/inventions/"+invention_id+"/sandbox",json={
        "snapshot_id":"snap-api","parameter_values":{"short_window":5},
        "costs_bps":{"spread":0.2,"commission":0.1,"slippage":0.2,"swap":0.0}})
    assert response.status_code==200
    payload=response.json()
    assert payload["promotion"]=="FORBIDDEN"
    assert payload["relationship_note"].startswith("The compiler used only")
    assert len(payload["ledger"]["assessment_id"]) == 64
    assert len(payload["run_ledger"]["run_id"]) == 64
    assert payload["run_ledger"]["preregistration_linkage_status"] == "UNLINKED_EXPLORATORY_NOT_ELIGIBLE"
    stored = ledger.list(invention_id, 10)
    assert len(stored) == 1
    assert stored[0]["assessment_id"] == payload["ledger"]["assessment_id"]
    assert stored[0]["evidence_integrity_status"] == "VERIFIED"
    assert stored[0]["assessment"]["raw_trade_records_persisted"] is False
    assert "trades" not in stored[0]["assessment"]
    assessment_id=payload["ledger"]["assessment_id"]
    fetched=client.get(
        "/api/research/inventions/"+invention_id+"/evaluations/"+assessment_id)
    assert fetched.status_code==200, fetched.text
    fetched_payload=fetched.json()
    assert fetched_payload["assessment_id"]==assessment_id
    assert fetched_payload["evidence_integrity_status"]=="VERIFIED"
    assert fetched_payload["evidence"]==stored[0]["evidence"]
    assert stored[0]["assessment"]["sandbox_run_id"] == payload["run_ledger"]["run_id"]
    run_response=client.get("/api/research/sandbox-runs/"+payload["run_ledger"]["run_id"])
    assert run_response.status_code==200, run_response.text
    run_payload=run_response.json()
    assert run_payload["integrity_status"]=="VERIFIED"
    assert run_payload["payload"]["report"]["trades"] == payload["trades"]
    assert run_payload["payload"]["report"]["fold_summaries"] == payload["fold_summaries"]
    run_list=client.get("/api/research/inventions/"+invention_id+"/sandbox-runs")
    assert run_list.status_code==200, run_list.text
    assert len(run_list.json()["items"])==1
    class TamperedSnapshots:
        def get(self, snapshot_id):
            data=snapshot()
            data["snapshot_id"]=snapshot_id
            data["candles"][10]["close"] *= 1.01
            normalized={k:v for k,v in data.items() if k!="checksum_sha256"}
            data["checksum_sha256"]=hashlib.sha256(json.dumps(
                normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                allow_nan=False).encode()).hexdigest()
            return data
    monkeypatch.setattr(main,"SNAPSHOTS",TamperedSnapshots())
    broken_reference=client.get("/api/research/sandbox-runs/"+payload["run_ledger"]["run_id"])
    assert broken_reference.status_code==409
    wrong_owner=client.get(
        "/api/research/inventions/"+"d"*64+"/evaluations/"+assessment_id)
    assert wrong_owner.status_code==404
    missing_assessment=client.get(
        "/api/research/inventions/"+invention_id+"/evaluations/"+"f"*64)
    assert missing_assessment.status_code==404
    missing=client.post("/api/research/inventions/"+"d"*64+"/sandbox",json={
        "snapshot_id":"snap-api"})
    assert missing.status_code==404


def test_sandbox_rejects_snapshot_content_checksum_mismatch():
    data=snapshot()
    for key in ("open","high","low","close"):
        data["candles"][100][key] *= 1.01
    with pytest.raises(ValueError,match="checksum does not match"):
        execute_sandbox(data,program(),"b"*64)


def test_sandbox_accepts_epoch_timestamps_supported_by_snapshot_registry():
    data=snapshot()
    for index,candle in enumerate(data["candles"]):
        candle["timestamp"]=1767225600+index*300
    normalized={k:v for k,v in data.items() if k!="checksum_sha256"}
    data["checksum_sha256"]=hashlib.sha256(json.dumps(normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    result=execute_sandbox(data,program(),"b"*64)
    assert result["status"]=="SANDBOX_EXECUTED_RESEARCH_ONLY"


def test_sandbox_rejects_insufficient_bars_per_requested_fold():
    data=snapshot(n=120)
    with pytest.raises(ValueError,match="insufficient untouched out-of-sample bars per fold"):
        execute_sandbox(data,program(folds=8,train_fraction=0.9),"b"*64)


def test_sandbox_api_binds_run_to_verified_preregistration_digest(monkeypatch, tmp_path):
    import hashlib
    import base64
    from datetime import datetime, timezone
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from fastapi.testclient import TestClient
    from app import main
    from app.research.invention import generate_inventions
    from app.research.invention_evaluation_registry import InventionEvaluationRegistry
    from app.research.multiplicity_registry import MultiplicityFamilyRegistry
    from app.research.scientific_preregistration_registry import ScientificPreregistrationRegistry
    from app.research.sandbox_run_registry import SandboxRunRegistry
    from app.data.provenance_attestation_registry import (
        ProvenanceAttestationRegistry, canonical_json,
    )

    specification=next(
        item for item in generate_inventions("SCALP",limit=32)
        if item["name"]=="bounded_momentum_baseline"
    )
    invention_id=specification["invention_id"]

    class FakeInventions:
        def list(self, limit=500):
            return [{"invention_id":invention_id,"family":"SCALP","specification":specification}]
        def get(self, requested_id):
            if requested_id != invention_id:
                return None
            return {"invention_id":invention_id,"family":"SCALP","specification":specification}

    class FakeSnapshots:
        def get(self, snapshot_id):
            data=snapshot()
            data["snapshot_id"]=snapshot_id
            normalized={k:v for k,v in data.items() if k!="checksum_sha256"}
            data["checksum_sha256"]=hashlib.sha256(json.dumps(
                normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,
                allow_nan=False).encode()).hexdigest()
            return data

    monkeypatch.setattr(main,"MULTIPLICITY_FAMILIES",MultiplicityFamilyRegistry(str(tmp_path/"families.sqlite")))
    monkeypatch.setattr(main,"SCIENTIFIC_PREREGISTRATIONS",ScientificPreregistrationRegistry(str(tmp_path/"prereg.sqlite")))
    monkeypatch.setattr(main,"INVENTIONS",FakeInventions())
    monkeypatch.setattr(main,"SNAPSHOTS",FakeSnapshots())
    monkeypatch.setattr(main,"INVENTION_ASSESSMENTS",InventionEvaluationRegistry(str(tmp_path/"assessments.sqlite")))
    monkeypatch.setattr(main,"SANDBOX_RUNS",SandboxRunRegistry(str(tmp_path/"runs.sqlite")))
    provenance_registry=ProvenanceAttestationRegistry(str(tmp_path/"provenance.sqlite"))
    private_key=Ed25519PrivateKey.generate()
    public_bytes=private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,format=serialization.PublicFormat.Raw)
    trusted_keys={"auditor-key-1":{
        "public_key":base64.b64encode(public_bytes).decode("ascii"),
        "issuer_id":"independent-auditor-001",
        "issuer_role":"INDEPENDENT_AUDITOR",
    }}
    monkeypatch.setattr(main,"PROVENANCE_ATTESTATIONS",provenance_registry)
    monkeypatch.setattr(main,"PROVENANCE_TRUSTED_KEYS",trusted_keys)

    family=main.MULTIPLICITY_FAMILIES.append({
        "contract_version":"imi-multiplicity-prereg-v1",
        "correction_method":"holm","alpha":0.05,
        "hypothesis_ids":["hypothesis-primary","hypothesis-secondary"],
        "selection_protocol":"Freeze all hypotheses before the OOS result is observed.",
    })
    method="bounded-momentum-v1\\nclose[t]-close[t-1]"
    method_sha=hashlib.sha256(method.encode()).hexdigest()
    mapping="This preregistered method is declared as a bounded research variant; no equivalence is asserted."
    prereg=main.SCIENTIFIC_PREREGISTRATIONS.append({
        "contract_version":"imi-preregistration-v1",
        "method_id":"bounded-momentum-v1",
        "method_sha256":method_sha,
        "method_definition":method,
        "invention_id":invention_id,
        "invention_method_binding":{
            "contract_version":"imi-invention-method-binding-v1",
            "invention_id":invention_id,
            "method_id":"bounded-momentum-v1",
            "method_sha256":method_sha,
            "relation":"RESEARCH_VARIANT",
            "mapping_statement":mapping,
            "mapping_sha256":hashlib.sha256(mapping.encode()).hexdigest(),
            "limitations":["The mapping is declared, not independently reviewed."],
        },
        "family":"SCALP",
        "hypothesis":"The frozen bounded method has positive net expectancy after all costs.",
        "primary_metric":"mean_net_return_bps",
        "alpha":0.05,"minimum_observations":100,
        "minimum_independent_clusters":30,"planned_looks":1,
        "bootstrap_replicates":2000,"bootstrap_block_length":8,
        "bootstrap_seed":20261220,"planned_holding_period_bars":1,
        "cost_model":{"spread_bps":0.2,"commission_bps":0.1,
                      "slippage_bps":0.2,"swap_bps":0.0},
        "data_plan":{"provider":"licensed-provider","license_reference":"lic-001",
                     "dataset_version":"dataset-001","snapshot_policy":"immutable"},
        "temporal_split":{"training_window":"expanding","purge_gap":"1 bar",
                          "oos_window":"chronological","holdout_policy":"sealed"},
        "multiple_testing":{
            "method":"Holm","hypothesis_family":"scalp-family-v1",
            "family_preregistration_id":family["family_id"],
            "family_preregistration_sha256":family["spec_sha256"],
            "primary_hypothesis_id":"hypothesis-primary",
        },
    })
    snap=FakeSnapshots().get("snap-linked")
    signed_receipt={
        "contract_version":"imi-source-license-attestation-v1",
        "attestation_scope":"SNAPSHOT_SOURCE_AND_LICENSE_REFERENCE",
        "snapshot_id":snap["snapshot_id"],
        "snapshot_checksum_sha256":snap["checksum_sha256"],
        "provider_id":snap["source"],
        "dataset_id":snap["provider_dataset_id"],
        "license_reference":snap["source_license_ref"],
        "source_timestamp":snap["source_timestamp"],
        "evidence_uri":"https://evidence.example.org/lic-001.pdf",
        "evidence_sha256":hashlib.sha256(b"license document reference").hexdigest(),
        "issuer_id":"independent-auditor-001",
        "issuer_role":"INDEPENDENT_AUDITOR",
        "issued_at":datetime.now(timezone.utc).isoformat(),
        "key_id":"auditor-key-1",
    }
    signed_receipt["signature"]=base64.b64encode(
        private_key.sign(canonical_json(signed_receipt).encode("utf-8"))
    ).decode("ascii")
    attestation=provenance_registry.append(snap,signed_receipt,trusted_keys)
    assert attestation["status"]=="INDEPENDENT_ATTESTOR_SIGNATURE_VERIFIED_CLAIM_ONLY"
    client=TestClient(main.app)
    missing_attestation=client.post(
        "/api/research/inventions/"+invention_id+"/sandbox",
        json={"snapshot_id":"snap-linked","preregistration_id":prereg["preregistration_id"],
              "parameter_values":{"short_window":5},
              "costs_bps":{"spread":0.2,"commission":0.1,"slippage":0.2,"swap":0.0}},
    )
    assert missing_attestation.status_code==422
    response=client.post(
        "/api/research/inventions/"+invention_id+"/sandbox",
        json={"snapshot_id":"snap-linked","preregistration_id":prereg["preregistration_id"],
              "provenance_attestation_id":attestation["attestation_id"],
              "parameter_values":{"short_window":5},
              "costs_bps":{"spread":0.2,"commission":0.1,"slippage":0.2,"swap":0.0}},
    )
    assert response.status_code==200, response.text
    payload=response.json()
    assert payload["run_ledger"]["preregistration_linkage_status"]=="DECLARED_PENDING_INDEPENDENT_REVIEW"
    run=main.SANDBOX_RUNS.get(payload["run_ledger"]["run_id"])
    assert run["payload"]["preregistration_id"]==prereg["preregistration_id"]
    assert run["payload"]["preregistration_sha256"]==prereg["preregistration_sha256"]
    assert run["payload"]["report"]["program_sha256"]==run["payload"]["evidence"]["program_sha256"]
    assert run["payload"]["evidence"]["provenance_attestation_id"]==attestation["attestation_id"]
    assert run["payload"]["report"]["provenance_attestation_status"]=="INDEPENDENT_ATTESTATION_VERIFIED_CLAIM_ONLY"
    fetched=client.get("/api/research/sandbox-runs/"+payload["run_ledger"]["run_id"])
    assert fetched.status_code==200, fetched.text
    class MissingPreregs:
        def get(self, record_id):
            return None
    monkeypatch.setattr(main,"SCIENTIFIC_PREREGISTRATIONS",MissingPreregs())
    missing_prereg=client.get("/api/research/sandbox-runs/"+payload["run_ledger"]["run_id"])
    assert missing_prereg.status_code==409
