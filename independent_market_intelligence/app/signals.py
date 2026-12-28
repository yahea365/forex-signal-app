import json, sqlite3
from datetime import datetime, timezone
from uuid import uuid4

FAMILIES={"SCALP","SWING","MULTI_DAY","FUTURE_TURNING_POINT"}
STATUSES={"ACTIVE","WAIT","HIT_TP","HIT_SL","EXPIRED","CANCELLED"}

class SignalStore:
    def __init__(self,path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS signals(
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, family TEXT NOT NULL,
                symbol TEXT NOT NULL, direction TEXT NOT NULL, reference_price REAL,
                entry_low REAL, entry_high REAL, stop_loss REAL, targets TEXT NOT NULL,
                horizon TEXT NOT NULL, probability REAL, data_status TEXT NOT NULL,
                rationale TEXT NOT NULL, status TEXT NOT NULL, outcome_note TEXT NOT NULL,
                source TEXT, source_timestamp TEXT, snapshot_id TEXT,
                session TEXT, regime TEXT, event_context TEXT, event_type TEXT, tool_id TEXT)""")
            cols={r[1] for r in db.execute("PRAGMA table_info(signals)")}
            for col in ("source TEXT","source_timestamp TEXT","snapshot_id TEXT",
                        "session TEXT","regime TEXT","event_context TEXT","event_type TEXT","tool_id TEXT"):
                if col.split()[0] not in cols: db.execute("ALTER TABLE signals ADD COLUMN "+col)

    def add(self,item):
        family=item["family"].upper()
        if family not in FAMILIES: raise ValueError("Unknown signal family")
        direction=item["direction"].upper()
        if direction not in {"BUY","SELL","WAIT"}: raise ValueError("direction must be BUY, SELL or WAIT")
        data_status=item.get("data_status","UNVERIFIED").upper()
        if direction!="WAIT":
            if data_status!="VALID": raise ValueError("Directional signal requires data_status=VALID")
            if not all(item.get(k) for k in ("source","source_timestamp","snapshot_id")):
                raise ValueError("Directional signal requires source, source_timestamp and snapshot_id provenance")
        probability=item.get("probability")
        if probability is not None and not 0<=probability<=1: raise ValueError("probability must be between 0 and 1")
        if item.get("entry_low") is not None and item.get("entry_high") is not None and item["entry_low"]>item["entry_high"]:
            raise ValueError("entry_low cannot exceed entry_high")
        session=item.get("session")
        if session is not None:
            session=str(session).strip().upper()
            if session not in {"ASIA","LONDON","NEW_YORK","OVERLAP","OFF_HOURS","UNKNOWN"}:
                raise ValueError("invalid session")
        regime=item.get("regime")
        if regime is not None:
            regime=str(regime).strip().upper()
            if regime not in {"TRENDING","RANGING","HIGH_VOLATILITY","LOW_VOLATILITY","TRANSITION","UNKNOWN"}:
                raise ValueError("invalid regime")
        event_context=item.get("event_context")
        if event_context is not None:
            event_context=str(event_context).strip().upper()
            if event_context not in {"PRE_RELEASE","RELEASE","POST_RELEASE","NO_EVENT","UNKNOWN"}:
                raise ValueError("invalid event_context")
        event_type=item.get("event_type")
        if event_type is not None:
            if not isinstance(event_type,str) or not event_type.strip() or len(event_type) > 64:
                raise ValueError("event_type must be a non-empty identifier of at most 64 characters")
            event_type=" ".join(event_type.strip().upper().split())
        tool_id=item.get("tool_id")
        if tool_id is not None and (not isinstance(tool_id,str) or not tool_id.strip() or len(tool_id)>128):
            raise ValueError("tool_id must be a non-empty identifier of at most 128 characters")
        sid=str(uuid4()); created=datetime.now(timezone.utc).isoformat()
        values=(sid,created,family,item["symbol"].upper(),direction,item.get("reference_price"),
            item.get("entry_low"),item.get("entry_high"),item.get("stop_loss"),
            json.dumps(item.get("targets",[])),item.get("horizon","unspecified"),probability,
            data_status,item.get("rationale",""),"WAIT" if direction=="WAIT" else "ACTIVE","",
            item.get("source"),item.get("source_timestamp"),item.get("snapshot_id"),
            session,regime,event_context,event_type,tool_id.strip() if tool_id else None)
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO signals VALUES("+",".join("?" for _ in values)+")",values)
        record=self.get(sid)
        try:
            from app.core.research_mirror import append_event
            append_event("SIGNAL_CARD_CREATED", sid, record, family=family, snapshot_id=record.get("snapshot_id"))
        except Exception:
            pass
        return record

    def get(self,sid):
        with sqlite3.connect(self.path) as db: row=db.execute("SELECT * FROM signals WHERE id=?",(sid,)).fetchone()
        return self._row(row) if row else None

    def list(self,family=None,limit=200):
        with sqlite3.connect(self.path) as db:
            if family: rows=db.execute("SELECT * FROM signals WHERE family=? ORDER BY created_at DESC LIMIT ?",(family.upper(),min(max(limit,1),500))).fetchall()
            else: rows=db.execute("SELECT * FROM signals ORDER BY created_at DESC LIMIT ?",(min(max(limit,1),500),)).fetchall()
        return [self._row(r) for r in rows]


    def list_all(self, family=None, batch_size=500):
        """Read the complete signal history in bounded SQLite batches."""
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or not 1 <= batch_size <= 5000:
            raise ValueError("batch_size must be between 1 and 5000")
        rows = []
        offset = 0
        with sqlite3.connect(self.path) as db:
            while True:
                if family:
                    batch = db.execute(
                        "SELECT * FROM signals WHERE family=? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                        (family.upper(), batch_size, offset),
                    ).fetchall()
                else:
                    batch = db.execute(
                        "SELECT * FROM signals ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                        (batch_size, offset),
                    ).fetchall()
                rows.extend(self._row(row) for row in batch)
                if len(batch) < batch_size:
                    break
                offset += len(batch)
        return rows

    def update_status(self,sid,status,note=""):
        status=status.upper()
        if status not in STATUSES: raise ValueError("Invalid signal status")
        with sqlite3.connect(self.path) as db: cur=db.execute("UPDATE signals SET status=?, outcome_note=? WHERE id=?",(status,note,sid))
        return self.get(sid) if cur.rowcount else None

    @staticmethod
    def _row(r):
        if not r:return None
        keys=("id","created_at","family","symbol","direction","reference_price","entry_low","entry_high",
            "stop_loss","targets","horizon","probability","data_status","rationale","status","outcome_note",
            "source","source_timestamp","snapshot_id","session","regime","event_context","event_type","tool_id")
        out=dict(zip(keys,r));out["targets"]=json.loads(out["targets"]);return out
