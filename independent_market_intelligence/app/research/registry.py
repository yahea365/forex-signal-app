import json, sqlite3
from datetime import datetime, timezone
from uuid import uuid4

class ExperimentRegistry:
    def __init__(self,path):
        self.path=path
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS experiments(
                id TEXT PRIMARY KEY, created_at TEXT NOT NULL, family TEXT NOT NULL,
                symbol TEXT NOT NULL, snapshot_id TEXT NOT NULL, status TEXT NOT NULL,
                result_json TEXT NOT NULL)""")

    def save(self,result):
        eid=str(uuid4()); created=datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.path) as db:
            db.execute("INSERT INTO experiments VALUES(?,?,?,?,?,?,?)",
                (eid,created,result["family"],result["symbol"],result["snapshot_id"],
                 result["status"],json.dumps(result,ensure_ascii=False)))
        return {"experiment_id":eid,"created_at":created,**result}

    def list(self,limit=100):
        with sqlite3.connect(self.path) as db:
            rows=db.execute("SELECT id,created_at,result_json FROM experiments ORDER BY created_at DESC LIMIT ?",
                            (min(max(int(limit),1),500),)).fetchall()
        return [{"experiment_id":r[0],"created_at":r[1],**json.loads(r[2])} for r in rows]
