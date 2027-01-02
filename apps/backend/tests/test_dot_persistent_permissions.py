"""Independent Guardian and disposable data stores; no installed models."""
from contextlib import closing
from pathlib import Path
import sqlite3
import json
import tempfile
from unittest import TestCase
from unittest.mock import patch

from nexus.agents import AgentTasks
from nexus.guardian import RuntimeGuardian, Policy
from nexus.guardian_storage import provision_guardian, open_guardian
from nexus.schema import SCHEMA_VERSION, initialize_schema, check_schema
from nexus.dot_dispatch import (binding_for, require_permission, list_permissions,
                                revoke_permission, check_binding)
from nexus.dot_permissions_persistent import available, issue, CREATE, REVOKE
from test_dot_dispatch import receipt, ACTIONS, GOAL


class PersistentPermissionTests(TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        app=root/"application"
        self.security=root/"security"
        app.mkdir(mode=0o700)
        self.security.mkdir(mode=0o700)
        self.path=app/"nexus.db"
        initialize_schema(self.path)
        self.store=AgentTasks(self.path)
        self.policy=Policy(allowed=ACTIONS)
        self.g=provision_guardian(self.security,self.path,self.policy,confirmed_quiesced=True)
        self.g.set_stopped(False)

    def bound(self, guardian=None, key=None):
        g=guardian or self.g
        return binding_for(g,receipt(g),"a"*32,key)

    def create(self):
        from nexus.dot_dispatch import PERMISSION_ACTIONS
        with self.g.authorized_publication(self.g.epoch,PERMISSION_ACTIONS):
            return issue(self.g,self.store,self.bound())

    def test_restart_fresh_binding_and_old_execution_denied(self):
        key=self.create()
        old=self.bound(key=key)
        require_permission(self.g,key,old,store=self.store)
        other=open_guardian(self.security,self.policy)
        fresh=self.bound(other,key)
        self.assertNotEqual(old["guardian_instance"],fresh["guardian_instance"])
        self.assertTrue(available(other,self.store))
        self.assertEqual(list_permissions(other,store=self.store)[0]["persistent"],True)
        require_permission(other,key,fresh,store=self.store)
        with self.assertRaises(PermissionError):
            require_permission(other,key,old,store=self.store)
        for k,v in (("goal_sha256","c"*64),("agent_revision",1),("model_revision",2),("agent","planner")):
            with self.assertRaises(PermissionError):
                require_permission(other,key,{**fresh,k:v},store=self.store)

    def test_revocation_survives_restored_metadata_same_inode_and_cross_runtime(self):
        key=self.create()
        bound=self.bound(key=key)
        task=self.store.submit_dot("reviewer",GOAL,bound)
        check_binding(self.g,self.store,task["id"],task,bound,None,None,check_model=False)
        with closing(self.store.connect()) as db:
            snapshot=tuple(db.execute("SELECT * FROM agent_dot_permissions").fetchone())
        another=open_guardian(self.security,self.policy)
        self.assertTrue(revoke_permission(another,key,store=self.store))
        with self.assertRaises(PermissionError):
            check_binding(self.g,self.store,task["id"],task,bound,None,None,check_model=False)
        # Stronger than a new-inode restore: reinsert the exact stale metadata.
        with closing(self.store.connect()) as db, db:
            db.execute("INSERT INTO agent_dot_permissions VALUES (?,?,?)",snapshot)
        reopened=open_guardian(self.security,self.policy)
        self.assertEqual(list_permissions(reopened,store=self.store),[])
        with self.assertRaises(PermissionError):
            require_permission(reopened,key,self.bound(reopened,key),store=self.store)
        self.assertTrue(reopened.audit(action=REVOKE+key))

    def test_stop_resume_and_new_inode_deny_prior_rule(self):
        key=self.create()
        other=open_guardian(self.security,self.policy)
        other.set_stopped(True)
        self.assertEqual(list_permissions(self.g,store=self.store),[])
        other.set_stopped(False)
        reopened=open_guardian(self.security,self.policy)
        with self.assertRaises(PermissionError):
            require_permission(reopened,key,self.bound(reopened,key),store=self.store)
        key=self.create()
        # Restore a copy of current database to a new location in the same profile.
        replacement=self.path.with_name("replacement.db")
        with closing(sqlite3.connect(self.path)) as src, closing(sqlite3.connect(replacement)) as dst:
            src.backup(dst)
        replacement.chmod(0o600)
        replacement.replace(self.path)
        restored=AgentTasks(self.path)
        self.assertEqual(list_permissions(self.g,store=restored),[])
        with self.assertRaises(PermissionError):
            require_permission(self.g,key,self.bound(key=key),store=restored)

    def test_no_standalone_authority_and_migration(self):
        standalone=RuntimeGuardian(self.path,self.policy)
        self.assertFalse(available(standalone,self.store))
        with self.assertRaises(PermissionError):
            issue(standalone,self.store,self.bound(standalone))
        with closing(self.store.connect()) as db, db:
            db.execute("DROP TABLE agent_dot_permissions")
            db.execute("DROP TABLE agent_inference_usage")
            db.execute("UPDATE schema_version SET version=21")
        initialize_schema(self.path)
        check_schema(self.path)
        with closing(self.store.connect()) as db:
            self.assertEqual(tuple(db.execute("SELECT version FROM schema_version").fetchone()),(SCHEMA_VERSION,))
            self.assertEqual(tuple(db.execute("SELECT count(*) FROM agent_dot_permissions").fetchone()),(0,))
            self.assertEqual(db.execute("SELECT count(*) FROM agent_inference_usage").fetchone()[0],0)

    def test_usage_migration_preserves_permission_metadata_and_independent_revocation(self):
        key = self.create()
        with closing(self.store.connect()) as db, db:
            before = tuple(db.execute("SELECT * FROM agent_dot_permissions WHERE id=?", (key,)).fetchone())
            db.execute("DROP TABLE agent_inference_usage")
            db.execute("UPDATE schema_version SET version=22")
        initialize_schema(self.path)
        check_schema(self.path)
        with closing(self.store.connect()) as db:
            after = tuple(db.execute("SELECT * FROM agent_dot_permissions WHERE id=?", (key,)).fetchone())
            self.assertEqual(before, after)
            self.assertEqual(db.execute("SELECT count(*) FROM agent_inference_usage").fetchone()[0], 0)
        reopened = open_guardian(self.security, self.policy)
        self.assertTrue(revoke_permission(reopened, key, store=self.store))
        with self.assertRaises(PermissionError):
            require_permission(self.g, key, self.bound(key=key), store=self.store)

    def test_missing_audit_tamper_and_failed_creation(self):
        key=self.create()
        with closing(self.store.connect()) as db, db:
            db.execute("UPDATE agent_dot_permissions SET audit_id=1 WHERE id=?",(key,))
        self.assertEqual(list_permissions(self.g,store=self.store),[])
        with self.assertRaises(PermissionError):
            require_permission(self.g,key,self.bound(key=key),store=self.store)
        with patch("nexus.dot_permissions_persistent._ledger_write",side_effect=sqlite3.OperationalError("fixture")):
            with self.assertRaises(PermissionError):
                self.create()
        # No metadata-only record is minted.
        with closing(self.store.connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM agent_dot_permissions").fetchone()[0],1)

    def test_revoke_known_id_without_metadata_and_reject_incompatible_migration(self):
        key=self.create()
        with closing(self.store.connect()) as db, db:
            snapshot=tuple(db.execute("SELECT * FROM agent_dot_permissions").fetchone())
            db.execute("DELETE FROM agent_dot_permissions")
        self.assertTrue(revoke_permission(self.g,key,store=self.store))
        with closing(self.store.connect()) as db, db:
            db.execute("INSERT INTO agent_dot_permissions VALUES (?,?,?)",snapshot)
        self.assertEqual(list_permissions(self.g,store=self.store),[])
        with closing(self.store.connect()) as db, db:
            db.execute("DROP TABLE agent_dot_permissions")
            db.execute("CREATE TABLE agent_dot_permissions (bad TEXT)")
            db.execute("UPDATE schema_version SET version=21")
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):
            initialize_schema(self.path)
        self.assertEqual(self.path.read_bytes(),before)

    def test_crash_after_independent_event_has_no_metadata_authority(self):
        # Inject failure at application metadata write after successful audit.
        with closing(self.store.connect()) as db, db:
            db.execute("CREATE TRIGGER fixture_fail BEFORE INSERT ON agent_dot_permissions BEGIN SELECT RAISE(ABORT,'fixture'); END")
        with self.assertRaises(PermissionError):
            self.create()
        self.assertTrue(any(item["action"].startswith(CREATE) for item in self.g.audit()))
        self.assertEqual(list_permissions(self.g,store=self.store),[])


from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock


class PersistentPermissionRouteTests(IsolatedAsyncioTestCase):
    async def test_managed_http_creation_restart_reuse_revocation(self):
        import httpx
        from fastapi import FastAPI
        from types import SimpleNamespace
        from nexus.agents_api import router
        from test_dot_dispatch import MODEL, NAME

        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            app_dir,security=root/"app",root/"security"
            app_dir.mkdir(mode=0o700)
            security.mkdir(mode=0o700)
            path=app_dir/"nexus.db"
            initialize_schema(path)
            store=AgentTasks(path)
            policy=Policy(allowed=ACTIONS)
            guardian=provision_guardian(security,path,policy,confirmed_quiesced=True)
            guardian.set_stopped(False)
            app=FastAPI()
            app.include_router(router)
            app.state.core=SimpleNamespace(guardian=guardian)
            app.state.agents=store
            app.state.memory=object()
            app.state.skills=None
            app.state.db=path
            profile={"name":NAME,"digest":"a"*64,"tasks":["planning"],"context_tokens":4096,
                     "quantization":"test","device":"cpu","ram_mib":128,"vram_mib":0,"quality":2,"latency":2}
            catalog=SimpleNamespace(list=lambda _: [{"identity":MODEL,"profile":profile,"revision":1}])
            provider=SimpleNamespace(installed=AsyncMock(return_value=[{"name":NAME,"digest":"a"*64}]))
            ram={"available":4*1024**3,"total":8*1024**3}
            called=[]
            def handler(req):
                payload=json.loads(req.content)
                self.assertEqual(payload["model"],NAME)
                self.assertEqual(payload["tools"],[])
                called.append(payload)
                return httpx.Response(200,json={"model":NAME,"done":True,"message":{"content":"Candidate"}})
            with patch("nexus.model_router_api.model_catalog",return_value=catalog), \
                 patch("nexus.model_router_api.local_provider",return_value=provider), \
                 patch("nexus.model_router_execution.OllamaCatalog",return_value=provider), \
                 patch("nexus.agents_api.check_resources"), \
                 patch("nexus.dot_preflight.snapshot",return_value={"ram":ram}), \
                 patch("nexus.dot_preflight.gpu_snapshot",return_value=[]), \
                 patch("nexus.model_router_execution.snapshot",return_value={"ram":ram}), \
                 patch("nexus.model_router_execution.gpu_snapshot",return_value=[]), \
                 patch("nexus.agent_planning.snapshot",return_value={"ram":ram}), \
                 patch("nexus.agent_planning.supports_local_attachment",new=AsyncMock(return_value=True)), \
                 patch("nexus.agent_planning.client",side_effect=lambda: httpx.AsyncClient(
                     base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler))):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://fixture") as client:
                    body={"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,"goal":GOAL,"confirmed":True}
                    async def preview_send(mode,key=None):
                        review=await client.post("/api/v1/agents/dots/preview",json=body)
                        self.assertEqual(review.status_code,200,review.text)
                        dispatch={**body,"review_id":review.json()["review_id"],"permission_mode":mode}
                        if key: dispatch["permission_id"]=key
                        return await client.post("/api/v1/agents/dots/dispatch",json=dispatch)
                    self.assertEqual((await client.get("/api/v1/agents/dots/permission-capabilities")).json(),{"persistent":True})
                    result=await preview_send("persistent")
                    self.assertEqual(result.status_code,200,result.text)
                    rules=(await client.get("/api/v1/agents/dots/permissions")).json()
                    self.assertTrue(rules[0]["persistent"])
                    key=rules[0]["id"]
                    app.state.core.guardian=open_guardian(security,policy)
                    app.state.agents=AgentTasks(path)
                    result=await preview_send("saved",key)
                    self.assertEqual(result.status_code,200,result.text)
                    self.assertEqual(len(called),2)
                    denied=await client.post(f"/api/v1/agents/dots/permissions/{key}/revoke",json={"confirmed":False})
                    self.assertEqual(denied.status_code,403)
                    revoked=await client.post(f"/api/v1/agents/dots/permissions/{key}/revoke",json={"confirmed":True})
                    self.assertEqual(revoked.status_code,200,revoked.text)
                    self.assertEqual((await preview_send("saved",key)).status_code,403)
                    self.assertEqual(len(called),2)
                    app.state.core.guardian=RuntimeGuardian(path,policy)
                    self.assertEqual((await client.get("/api/v1/agents/dots/permission-capabilities")).json(),{"persistent":False})
                    self.assertEqual((await preview_send("persistent")).status_code,403)
                    self.assertEqual(len(called),2)
