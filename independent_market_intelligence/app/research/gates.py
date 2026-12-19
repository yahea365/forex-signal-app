from dataclasses import dataclass

@dataclass(frozen=True)
class GateResult:
    approved: bool
    reasons: tuple[str, ...]

def acceptance_gates(evidence: dict | None) -> GateResult:
    """Fail-closed five-gate policy. Missing evidence is a rejection, not an assumption."""
    evidence = evidence or {}
    required = {
        "mathematical_validity": "mathematical validity not demonstrated",
        "statistical_validity": "statistical validity not demonstrated",
        "data_sufficiency": "data/information sufficiency not demonstrated",
        "temporal_oos": "temporal out-of-sample validation not demonstrated",
        "net_economic_validity": "net economic validity after all costs not demonstrated",
    }
    failures = tuple(message for key, message in required.items() if evidence.get(key) is not True)
    return GateResult(not failures, failures)
