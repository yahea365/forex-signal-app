"""Conservative join between scheduled calendar rows and official release feed items."""
from __future__ import annotations
import re
from datetime import datetime, timezone

def _aware(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)

def _family(title: str) -> str | None:
    text = re.sub(r"[^A-Z0-9]+", " ", str(title or "").upper()).strip()
    rules = (
        (r"\b(CPI|CPIH|CONSUMER PRICE INDEX|CONSUMER PRICE INFLATION|CONSUMER PRICES INDEX)\b", "CPI"),
        (r"\b(EMPLOYMENT SITUATION|NON FARM PAYROLLS?|PAYROLLS|UNEMPLOYMENT RATE|LABOUR MARKET|LABOR MARKET|EMPLOYMENT|UNEMPLOYMENT|VACANCIES|EARNINGS AND WORKING HOURS|PAY AS YOU EARN)\b", "EMPLOYMENT"),
        (r"\b(PPI|PRODUCER PRICE INDEX|PRODUCER PRICE INFLATION)\b", "PPI"),
        (r"\b(FOMC|FEDERAL FUNDS RATE|FED RATE DECISION|MONETARY POLICY)\b", "FED_MONETARY"),
        (r"\b(GDP|GROSS DOMESTIC PRODUCT)\b", "BEA_RELEASE"),
        (r"\b(ECB|EUROPEAN CENTRAL BANK|GOVERNING COUNCIL)\b", "ECB_MONETARY"),
        (r"\b(RETAIL SALES)\b", "RETAIL_SALES"),
    )
    for pattern, family in rules:
        if re.search(pattern, text):
            return family
    return None

def attach_official_release_evidence(calendar_records: list[dict], release_records: list[dict], max_distance_seconds: int = 43200) -> list[dict]:
    """Attach only a unique family/currency match close to its scheduled time."""
    if not isinstance(calendar_records, list) or not isinstance(release_records, list):
        raise ValueError("calendar_records and release_records must be lists")
    if type(max_distance_seconds) is not int or not 1 <= max_distance_seconds <= 86400:
        raise ValueError("max_distance_seconds must be between 1 and 86400")
    releases = []
    for row in release_records:
        if not isinstance(row, dict):
            continue
        published = _aware(row.get("actual_published_at"))
        if published is not None:
            releases.append((row, published))
    output = []
    for calendar in calendar_records:
        if not isinstance(calendar, dict):
            raise ValueError("calendar records must contain objects")
        item = dict(calendar)
        family = _family(item.get("event_name", ""))
        scheduled = _aware(item.get("scheduled_at") or item.get("event_timestamp"))
        currency = str(item.get("currency") or "").strip().upper()
        if not family or scheduled is None or not currency:
            output.append(item)
            continue
        candidates = [(release, published) for release, published in releases
            if str(release.get("event_family") or "").upper() == family
            and str(release.get("currency") or "").upper() == currency
            and abs((published - scheduled).total_seconds()) <= max_distance_seconds]
        if len(candidates) != 1:
            output.append(item)
            continue
        release, published = candidates[0]
        provenance = release.get("publication_time_provenance")
        if not isinstance(provenance, dict):
            output.append(item)
            continue
        item["actual_published_at"] = published.isoformat()
        item["publication_source_id"] = release.get("provider_id")
        item["publication_evidence_id"] = release.get("evidence_id")
        item["publication_time_provenance"] = dict(provenance)
        item["official_release_event_id"] = release.get("evidence_id")
        item["calendar_retrieved_at"] = item.get("retrieved_at")
        observed = [_aware(item.get("retrieved_at")), _aware(release.get("retrieved_at"))]
        observed = [value for value in observed if value is not None]
        if observed:
            item["retrieved_at"] = max(observed).isoformat()
        item["timestamp_semantics"] = "SCHEDULED_TIME_PLUS_OFFICIAL_FEED_PUBLICATION_ATTESTATION"
        output.append(item)
    return output