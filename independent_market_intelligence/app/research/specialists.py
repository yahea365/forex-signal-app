from dataclasses import dataclass

@dataclass(frozen=True)
class ReviewFinding:
    specialist: str
    verdict: str
    findings: tuple[str, ...]

ROLES=("Data Steward","Quant Statistician","Microstructure Researcher",
       "Signal Engineer","Risk & Execution Reviewer","Adversarial Auditor")

def review_candidate(candidate: dict, evidence: dict | None = None):
    evidence=evidence or {}
    findings=[]
    data_ok=(candidate.get("data_status")=="VALID" and all(
        candidate.get(k) for k in ("source","source_timestamp","snapshot_id")))
    findings.append(ReviewFinding("Data Steward","PASS" if data_ok else "BLOCK",
        () if data_ok else ("Provenance is missing or data is not VALID.",)))
    stat_ok=evidence.get("statistical_validity") is True and evidence.get("temporal_oos") is True
    findings.append(ReviewFinding("Quant Statistician","PASS" if stat_ok else "BLOCK",
        () if stat_ok else ("No verified statistical and temporal out-of-sample evidence.",)))
    micro_ok=evidence.get("microstructure_review") is True
    findings.append(ReviewFinding("Microstructure Researcher","PASS" if micro_ok else "BLOCK",
        () if micro_ok else ("Spread, liquidity, session and execution effects are not reviewed.",)))
    signal_ok=bool(candidate.get("rationale")) and candidate.get("family") in {
        "SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}
    findings.append(ReviewFinding("Signal Engineer","PASS" if signal_ok else "BLOCK",
        () if signal_ok else ("Candidate contract or family is incomplete.",)))
    risk_ok=evidence.get("net_economic_validity") is True and evidence.get("risk_review") is True
    findings.append(ReviewFinding("Risk & Execution Reviewer","PASS" if risk_ok else "BLOCK",
        () if risk_ok else ("Net-of-cost economics and risk review are not demonstrated.",)))
    adversarial_ok=evidence.get("adversarial_review") is True
    findings.append(ReviewFinding("Adversarial Auditor","PASS" if adversarial_ok else "BLOCK",
        () if adversarial_ok else ("Independent adversarial review is outstanding.",)))
    return findings
