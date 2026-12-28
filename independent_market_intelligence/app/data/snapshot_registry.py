from __future__ import annotations
import hashlib, json, math, sqlite3
from datetime import datetime, timezone
from pathlib import Path

class SnapshotConflict(ValueError):
    pass

class SnapshotRegistry:
    MAX_BYTES = 20 * 1024 * 1024
    MAX_CANDLES = 200_000

    def __init__(self, path: str):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS market_snapshots(
                snapshot_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, symbol TEXT NOT NULL,
                timeframe TEXT NOT NULL, source TEXT NOT NULL, source_timestamp TEXT NOT NULL,
                candle_count INTEGER NOT NULL, checksum_sha256 TEXT NOT NULL, payload_json TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_created ON market_snapshots(created_at DESC)")
            db.execute("""CREATE TRIGGER IF NOT EXISTS market_snapshots_no_update
                BEFORE UPDATE ON market_snapshots
                BEGIN SELECT RAISE(ABORT, 'market snapshot ledger is append-only'); END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS market_snapshots_no_delete
                BEFORE DELETE ON market_snapshots
                BEGIN SELECT RAISE(ABORT, 'market snapshot ledger is append-only'); END""")

    @classmethod
    def normalize_and_validate(cls, payload):
        required=("snapshot_id","symbol","timeframe","source","source_timestamp","candles")
        if not isinstance(payload,dict) or any(not payload.get(k) for k in required):
            raise ValueError("Snapshot ID, symbol, timeframe, source, timestamp and candles are required")
        candles=payload["candles"]
        if not isinstance(candles,list) or not 120 <= len(candles) <= cls.MAX_CANDLES:
            raise ValueError("Snapshot must contain between 120 and 200000 candles")
        try:
            source_time=datetime.fromisoformat(str(payload["source_timestamp"]).replace("Z","+00:00"))
            if source_time.tzinfo is None or source_time.utcoffset() is None: raise ValueError()
        except (TypeError,ValueError) as exc:
            raise ValueError("source_timestamp must be timezone-aware ISO-8601") from exc
        previous=None
        last_candle_epoch=None
        for i,c in enumerate(candles):
            if not isinstance(c,dict): raise ValueError(f"Candle {i} must be an object")
            vals=[c.get(k) for k in ("open","high","low","close")]
            if any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in vals):
                raise ValueError(f"OHLC values must be finite positive numbers at candle {i}")
            o,h,lo,cl=vals
            if h<max(o,cl,lo) or lo>min(o,cl,h): raise ValueError(f"Invalid OHLC range at candle {i}")
            ts=c.get("timestamp")
            if type(ts) in (int,float) and math.isfinite(ts): order=float(ts)
            elif isinstance(ts,str):
                try:
                    parsed=datetime.fromisoformat(ts.replace("Z","+00:00"))
                    if parsed.tzinfo is None or parsed.utcoffset() is None: raise ValueError()
                    order=parsed.timestamp()
                except ValueError as exc: raise ValueError(f"Timezone-aware candle timestamp required at {i}") from exc
            else: raise ValueError(f"Invalid candle timestamp at {i}")
            if previous is not None and order<=previous: raise ValueError("Candle timestamps must be strictly increasing")
            previous=order
            last_candle_epoch=order
        if last_candle_epoch is not None and source_time.timestamp() < last_candle_epoch:
            raise ValueError("source_timestamp cannot precede the latest candle timestamp")
        normalized={"snapshot_id":str(payload["snapshot_id"]).strip(),"symbol":str(payload["symbol"]).strip().upper(),
            "timeframe":str(payload["timeframe"]).strip().upper(),"source":str(payload["source"]).strip(),
            "source_timestamp":source_time.astimezone(timezone.utc).isoformat(),
            "source_license_ref":str(payload.get("source_license_ref") or "").strip(),
            "provider_dataset_id":str(payload.get("provider_dataset_id") or "").strip(),
            "candles":candles}
        if any(not normalized[k] for k in ("snapshot_id","symbol","timeframe","source")):
            raise ValueError("Snapshot provenance fields cannot be blank")
        try: serialized=json.dumps(normalized,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
        except (TypeError,ValueError) as exc: raise ValueError("Snapshot must contain finite JSON-compatible values") from exc
        size=len(serialized.encode("utf-8"))
        if size>cls.MAX_BYTES: raise ValueError("Snapshot exceeds the 20 MiB storage limit")
        return normalized,hashlib.sha256(serialized.encode("utf-8")).hexdigest(),size

    def save(self,payload):
        normalized,checksum,size=self.normalize_and_validate(payload)
        created=datetime.now(timezone.utc).isoformat()
        serialized=json.dumps(normalized,ensure_ascii=False,separators=(",",":"),allow_nan=False)
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT checksum_sha256,created_at,candle_count FROM market_snapshots WHERE snapshot_id=?",
                (normalized["snapshot_id"],)).fetchone()
            if row:
                if row[0]!=checksum: raise SnapshotConflict("snapshot_id already exists with different content; snapshots are immutable")
                result={"snapshot_id":normalized["snapshot_id"],"checksum_sha256":checksum,"created_at":row[1],
                    "candle_count":row[2],"size_bytes":size,"status":"ALREADY_STORED"}
                stored={**normalized,"created_at":row[1],"checksum_sha256":checksum}
                try:
                    from app.core.research_mirror import set_cached_json, append_event
                    set_cached_json(f"imi:snapshot:{normalized['snapshot_id']}",stored,ttl_seconds=300)
                    append_event("MARKET_SNAPSHOT_VERIFIED",normalized["snapshot_id"],stored,
                                 family=None,snapshot_id=normalized["snapshot_id"])
                except Exception:
                    pass
                return result
            db.execute("INSERT INTO market_snapshots VALUES(?,?,?,?,?,?,?,?,?)",
                (normalized["snapshot_id"],created,normalized["symbol"],normalized["timeframe"],normalized["source"],
                 normalized["source_timestamp"],len(normalized["candles"]),checksum,serialized))
        stored={**normalized,"created_at":created,"checksum_sha256":checksum}
        try:
            from app.core.research_mirror import set_cached_json, append_event
            set_cached_json(f"imi:snapshot:{normalized['snapshot_id']}",stored,ttl_seconds=300)
            append_event("MARKET_SNAPSHOT_VERIFIED",normalized["snapshot_id"],stored,
                         family=None,snapshot_id=normalized["snapshot_id"])
        except Exception:
            pass
        return {"snapshot_id":normalized["snapshot_id"],"checksum_sha256":checksum,"created_at":created,
            "candle_count":len(normalized["candles"]),"size_bytes":size,"status":"STORED"}

    def get(self,snapshot_id):
        cache_key=f"imi:snapshot:{snapshot_id}"
        try:
            from app.core.research_mirror import get_cached_json, delete_cached_json
            cached=get_cached_json(cache_key)
            if isinstance(cached,dict):
                raw={k:v for k,v in cached.items() if k not in {"created_at","checksum_sha256"}}
                normalized,actual,_=self.normalize_and_validate(raw)
                if normalized.get("snapshot_id")==snapshot_id and actual==cached.get("checksum_sha256"):
                    return cached
                delete_cached_json(cache_key)
        except Exception:
            pass
        with sqlite3.connect(self.path) as db:
            row=db.execute("""SELECT snapshot_id,created_at,symbol,timeframe,source,
                source_timestamp,candle_count,checksum_sha256,payload_json
                FROM market_snapshots WHERE snapshot_id=?""",(snapshot_id,)).fetchone()
        if not row: return None
        try:
            payload=json.loads(row[8])
            serialized=json.dumps(payload,sort_keys=True,separators=(",",":"),
                                  ensure_ascii=False,allow_nan=False)
            stored_payload_checksum=hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("Stored snapshot schema or JSON integrity verification failed") from exc
        if stored_payload_checksum!=row[7]:
            raise RuntimeError("Stored snapshot indexed metadata or checksum verification failed")
        try:
            normalized,actual,_=self.normalize_and_validate(payload)
        except (TypeError,ValueError,json.JSONDecodeError) as exc:
            raise RuntimeError("Stored snapshot schema or JSON integrity verification failed") from exc
        if (normalized!=payload or actual!=row[7]
                or payload.get("snapshot_id")!=row[0]
                or payload.get("symbol")!=row[2]
                or payload.get("timeframe")!=row[3]
                or payload.get("source")!=row[4]
                or payload.get("source_timestamp")!=row[5]
                or len(payload.get("candles",[]))!=row[6]):
            raise RuntimeError("Stored snapshot indexed metadata or checksum verification failed")
        payload["created_at"]=row[1]; payload["checksum_sha256"]=row[7]
        try:
            from app.core.research_mirror import set_cached_json, append_event
            set_cached_json(f"imi:snapshot:{snapshot_id}",payload,ttl_seconds=300)
            append_event("MARKET_SNAPSHOT_VERIFIED",snapshot_id,payload,
                         family=None,snapshot_id=snapshot_id)
        except Exception:
            pass
        return payload

    def list(self,limit=100):
        if isinstance(limit,bool) or not isinstance(limit,int) or not 1<=limit<=500:
            raise ValueError("limit must be between 1 and 500")
        with sqlite3.connect(self.path) as db:
            rows=db.execute("""SELECT snapshot_id FROM market_snapshots
                ORDER BY created_at DESC LIMIT ?""",(limit,)).fetchall()
        result=[]
        for (snapshot_id,) in rows:
            payload=self.get(snapshot_id)
            if payload is None:
                raise RuntimeError("snapshot disappeared during integrity-checked listing")
            result.append({
                "snapshot_id":payload["snapshot_id"],
                "created_at":payload["created_at"],
                "symbol":payload["symbol"],
                "timeframe":payload["timeframe"],
                "source":payload["source"],
                "source_timestamp":payload["source_timestamp"],
                "candle_count":len(payload["candles"]),
                "checksum_sha256":payload["checksum_sha256"],
            })
        return result
