import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import sqlite3
import agent_lifecycle as lifecycle

class AgentLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/"nexus.db"
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TABLE agents(id TEXT PRIMARY KEY,name TEXT,role TEXT,status TEXT,current_task TEXT,updated_at TEXT)")
            db.execute("INSERT INTO agents VALUES('planner','Planner','Planning','idle',NULL,'now')")
        self.patch=patch.object(lifecycle,"DB_PATH",self.db); self.patch.start()
        lifecycle.init_lifecycle()
    def tearDown(self):
        self.patch.stop(); self.temp.cleanup()
    def test_task_lifecycle_and_dependency(self):
        first=lifecycle.create_task("planner","Primeira tarefa")
        second=lifecycle.create_task("planner","Segunda tarefa",dependencies=[first["id"]])
        with self.assertRaises(ValueError): lifecycle.claim_task("planner",second["id"])
        lifecycle.claim_task("planner",first["id"])
        lifecycle.heartbeat(first["id"])
        lifecycle.update_task_status(first["id"],"completed",result="ok")
        claimed=lifecycle.claim_task("planner",second["id"])
        self.assertEqual(claimed["status"],"working")
    def test_recovery_of_expired_lease(self):
        task=lifecycle.create_task("planner","Interrompida")
        lifecycle.claim_task("planner",task["id"])
        with sqlite3.connect(self.db) as db:
            db.execute("UPDATE agent_tasks SET lease_until='2000-01-01T00:00:00+00:00' WHERE id=?",(task["id"],))
        recovered=lifecycle.recover_interrupted_tasks()
        self.assertEqual(recovered,[task["id"]])
        self.assertEqual(lifecycle.list_tasks()[0]["status"],"interrupted")
    def test_reject_invalid_priority(self):
        with self.assertRaises(ValueError): lifecycle.create_task("planner","X",priority=9)

if __name__=="__main__": unittest.main()
