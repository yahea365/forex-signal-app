"""Additive PostgreSQL research-event mirror and Redis snapshot cache.

SQLite remains authoritative during the shadow phase. Mirror failures never
block research capture; every mirrored event is append-only and checksum-bound.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
from functools import lru_cache

logger = logging.getLogger(__name__)


def _canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _mirror_enabled() -> bool:
    return os.getenv("IMI_POSTGRES_SHADOW_MIRROR_ENABLED", "false").strip().lower() == "true"


def _cache_enabled() -> bool:
    return os.getenv("IMI_REDIS_CACHE_ENABLED", "false").strip().lower() == "true"


def append_event(event_type: str, entity_id: str, payload: dict, family: str | None = None,
                 snapshot_id: str | None = None) -> dict:
    if not _mirror_enabled():
        return {"status": "DISABLED"}
    url = os.getenv("IMI_DATABASE_URL", "").strip()
    if not url:
        return {"status": "SKIPPED_NO_DATABASE_URL"}
    event_type = str(event_type).strip().upper()
    entity_id = str(entity_id).strip()
    if not event_type or not entity_id or not isinstance(payload, dict):
        raise ValueError("event_type, entity_id and object payload are required")
    serialized = _canonical(payload)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    event_id = "IMI-EVT-" + hashlib.sha256(f"{event_type}:{entity_id}".encode()).hexdigest()[:32]
    try:
        import psycopg
        with psycopg.connect(url, connect_timeout=3) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """INSERT INTO imi_shadow.research_events
                       (event_id,event_type,entity_id,family,snapshot_id,payload_json,payload_sha256)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s)
                       ON CONFLICT (event_type,entity_id) DO NOTHING
                       RETURNING payload_sha256""",
                    (event_id,event_type,entity_id,family,snapshot_id,serialized,digest),
                )
                inserted = cursor.fetchone()
                if inserted:
                    status = "STORED"
                else:
                    cursor.execute(
                        "SELECT payload_sha256 FROM imi_shadow.research_events WHERE event_type=%s AND entity_id=%s",
                        (event_type,entity_id),
                    )
                    existing = cursor.fetchone()
                    if not existing or existing[0].strip() != digest:
                        raise RuntimeError("PostgreSQL shadow event identity conflicts with different content")
                    status = "ALREADY_PRESENT"
        return {"status": status, "event_id": event_id, "payload_sha256": digest}
    except Exception as exc:
        logger.warning("IMI PostgreSQL shadow mirror unavailable: %s", type(exc).__name__)
        return {"status": "ERROR", "error_type": type(exc).__name__}


@lru_cache(maxsize=1)
def _redis_client():
    if not _cache_enabled():
        return None
    url = os.getenv("IMI_REDIS_URL", "").strip()
    if not url:
        return None
    import redis
    return redis.Redis.from_url(
        url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1,
        health_check_interval=30,
    )


def get_cached_json(key: str):
    if not _cache_enabled():
        return None
    try:
        client = _redis_client()
        raw = client.get(key) if client else None
        return json.loads(raw) if raw else None
    except Exception as exc:
        logger.debug("IMI Redis cache read unavailable: %s", type(exc).__name__)
        return None


def set_cached_json(key: str, value: dict, ttl_seconds: int = 300) -> bool:
    if not _cache_enabled():
        return False
    try:
        client = _redis_client()
        if client is None:
            return False
        client.setex(key, max(1, int(ttl_seconds)), _canonical(value))
        return True
    except Exception as exc:
        logger.debug("IMI Redis cache write unavailable: %s", type(exc).__name__)
        return False


def delete_cached_json(key: str) -> None:
    try:
        client = _redis_client()
        if client is not None:
            client.delete(key)
    except Exception:
        return
