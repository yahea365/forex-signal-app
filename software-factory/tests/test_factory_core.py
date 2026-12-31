import tempfile
import unittest
from pathlib import Path
from factory_core import FactoryLedger, TaskManifest, safe_workspace_path

class FactoryCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)/"workspace"
        self.ledger=FactoryLedger(Path(self.tmp.name)/"data"/"factory.sqlite",self.root)
    def tearDown(self): self.tmp.cleanup()
    def manifest(self, **kw):
        d=dict(project_id="demo",title="Build demo",goal="Create a tested demo app",workspace="demo",idempotency_key="one")
        d.update(kw); return TaskManifest(**d)
    def test_create_idempotent(self):
        a=self.ledger.create_task(self.manifest()); b=self.ledger.create_task(self.manifest())
        self.assertEqual(a["id"],b["id"]); self.assertEqual(b["state"],"queued")
    def test_path_traversal_rejected(self):
        with self.assertRaises(ValueError): safe_workspace_path(self.root,"../../etc/passwd")
    def test_claim_and_transition(self):
        t=self.ledger.create_task(self.manifest(idempotency_key="task-2"))
        claimed=self.ledger.claim_next("worker-1"); self.assertEqual(claimed["id"],t["id"])
        self.ledger.transition(t["id"],"building","worker-1")
        self.ledger.transition(t["id"],"testing","worker-1")
        self.ledger.transition(t["id"],"auditing","worker-1")
        self.ledger.transition(t["id"],"completed","chief")
        self.assertEqual(self.ledger.get_task(t["id"])["state"],"completed")
    def test_invalid_transition_rejected(self):
        t=self.ledger.create_task(self.manifest(idempotency_key="task-3"))
        with self.assertRaises(ValueError): self.ledger.transition(t["id"],"completed","operator")
    def test_event_log(self):
        t=self.ledger.create_task(self.manifest(idempotency_key="task-4"))
        self.assertEqual(self.ledger.events(t["id"])[0]["event"],"task_created")

if __name__ == "__main__": unittest.main()
