import json, sqlite3
from datetime import datetime, timezone
from uuid import uuid4

FAMILIES = {"SCALP", "SWING", "MULTI_DAY", "FUTURE_TURNING_POINT"}
STATUSES = {"ACTIVE", "WAIT", "HIT_TP", "HIT_SL", "EXPIRED", "CANCELLED"}

class SignalStore:
    def __init__(self, path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS signals(
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, family TEXT NOT NULL,
                symbol TEXT NOT NULL, direction TEXT NOT NULL, reference_price REAL,
                entry_low REAL, entry_high REAL, stop_loss REAL, targets TEXT NOT NULL,
                horizon TEXT NOT NULL, probability REAL, data_status TEXT NOT NULL,
                rationale TEXT NOT NULL, status TEXT NOT NULL, outcome_note TEXT NOT NULL)""")

    def add(self, item):
        family=item["family"].upper()
        if family not in FAMILIES: raise ValueError("Unknown signal family")
        direction=item["direction"].upper()
        if direction not in {"BUY","SELL","WAIT"}: raise ValueError("direction must be BUY, SELL or WAIT")
        data_status=item.get("data_status","UNVERIFIED").upper()
        # A directional signal must never be published without validated source data.
        if direction != "WAIT" and data_status != "VALID":
            raise ValueError("Directional signal requires data_status=VALID")
        probability=item.get("probability")
        if probability is not None and not 0 <= probability <= 1:
            raise ValueError("probability must be between 0 and 1")
        sid=str(uuid4()); created=datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO signals VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid,created,family,item["symbol"].upper(),direction,item.get("reference_price"),
                 item.get("entry_low"),item.get("entry_high"),item.get("stop_loss"),
                 json.dumps(item.get("targets",[])),item.get("horizon","unspecified"),probability,
                 data_status,item.get("rationale",""),"WAIT" if direction=="WAIT" else "ACTIVE",""))
        return self.get(sid)

    def get(self, sid):
        with sqlite3.connect(self.path) as db:
            row=db.execute("SELECT * FROM signals WHERE id=?",(sid,)).fetchone()
        return self._row(row) if row else None

    def list(self, family=None, limit=200):
        with sqlite3.connect(self.path) as db:
            if family:
                rows=db.execute("SELECT * FROM signals WHERE family=? ORDER BY created_at DESC LIMIT ?",
                    (family.upper(),min(max(limit,1),500))).fetchall()
            else:
                rows=db.execute("SELECT * FROM signals ORDER BY created_at DESC LIMIT ?",
                    (min(max(limit,1),500),)).fetchall()
        return [self._row(r) for r in rows]

    def update_status(self, sid, status, note=""):
        status=status.upper()
        if status not in STATUSES: raise ValueError("Invalid signal status")
        with sqlite3.connect(self.path) as db:
            cur=db.execute("UPDATE signals SET status=?, outcome_note=? WHERE id=?",(status,note,sid))
        return self.get(sid) if cur.rowcount else None

    @staticmethod
    def _row(r):
        if not r: return None
        keys=("id","created_at","family","symbol","direction","reference_price","entry_low","entry_high",
              "stop_loss","targets","horizon","probability","data_status","rationale","status","outcome_note")
        out=dict(zip(keys,r)); out["targets"]=json.loads(out["targets"])
        return out
