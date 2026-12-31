"""Disposable SQLite and mocked local provider; no real model or active profile."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch
import json

from nexus.agents import AgentTasks
from nexus.dot_dispatch import ReviewBook, binding_for, check_binding, issue_permission, require_permission, list_permissions, revoke_permission
from nexus.guardian import RuntimeGuardian, Policy
from nexus.schema import initialize_schema, check_schema

NAME = "local:test"
MODEL = NAME+"@"+"a"*64
GOAL = "Revisar exemplo sintético"
ACTIONS = frozenset({"agents.read","agents.write","agents.run","models.read","resources.read","chat.generate",
                     "skills.read","skills.run","guardian.read","guardian.stop","guardian.resume"})


def receipt(guardian, skill=None):
    return {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":skill,
            "goal_sha256":sha256(GOAL.encode()).hexdigest(),"agent_revision":0,"model_revision":1,
            "guardian_epoch":guardian.epoch,"review_only":True,"authorization_to_execute":False,
            "queued":False,"inference_executed":False}


def fixture(path):
    initialize_schema(path)
    return AgentTasks(path),RuntimeGuardian(path,Policy(allowed=ACTIONS))


class DotQueueTests(TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"nexus.db"
        self.store,self.g=fixture(self.path)

    def bind(self, skill=None):
        review=ReviewBook().issue(self.g,receipt(self.g,skill))
        return binding_for(self.g,receipt(self.g,skill),review["review_id"])

    def test_review_single_use_exact_intent_restart_and_stop(self):
        book=ReviewBook()
        args=dict(agent="reviewer",provider="ollama",model=MODEL,skill=None,goal=GOAL)
        row=book.issue(self.g,receipt(self.g))
        self.assertEqual(book.consume(self.g,row["review_id"],**args),receipt(self.g))
        with self.assertRaises(PermissionError):
            book.consume(self.g,row["review_id"],**args)
        row=book.issue(self.g,receipt(self.g))
        with self.assertRaises(PermissionError):
            book.consume(self.g,row["review_id"],**{**args,"goal":"different"})
        row=book.issue(self.g,receipt(self.g))
        other=RuntimeGuardian(self.path,Policy(allowed=ACTIONS))
        with self.assertRaises(PermissionError):
            book.consume(other,row["review_id"],**args)
        row=book.issue(self.g,receipt(self.g))
        self.g.set_stopped(True)
        self.g.set_stopped(False)
        with self.assertRaises(PermissionError):
            book.consume(self.g,row["review_id"],**args)
        row=book.issue(self.g,receipt(self.g))
        with patch("nexus.dot_dispatch.monotonic",return_value=10**12):
            with self.assertRaises(PermissionError):
                book.consume(self.g,row["review_id"],**args)

    def test_queue_binding_atomic_legacy_bypass_denied_and_restart_interrupts(self):
        binding=self.bind()
        task=self.store.submit_dot("reviewer",GOAL,binding)
        key=task["id"]
        self.assertEqual(self.store.dot_binding(key),binding)
        self.assertEqual(task["dot"]["model"],MODEL)
        self.assertEqual(self.store.history("reviewer")[0]["dot"],task["dot"])
        with self.assertRaises(PermissionError):
            self.store.run(key,self.g)
        with self.assertRaises(PermissionError):
            self.store.transition(key,"queued","running")
        self.assertFalse(self.store.pause(key))
        self.assertFalse(self.store.resume(key))
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.submit_dot("reviewer",GOAL,binding)
        self.assertEqual(len(self.store.list()),1)
        self.store.close()
        reopened=AgentTasks(self.path)
        self.assertEqual(reopened.get(key)["state"],"interrupted")
        self.assertEqual(reopened.dot_binding(key),binding)
        self.assertFalse(reopened.resume(key))
        self.assertFalse(reopened.transition(key,"queued","running",dot_review=binding["review_id"]))

    def test_standing_permission_exact_scope_revocation_stop_restart_and_audit(self):
        original=self.bind()
        key=issue_permission(self.g,original)
        self.assertEqual(list_permissions(self.g)[0]["id"],key)
        bound={**original,"permission_id":key}
        require_permission(self.g,key,bound)
        for field,value in (("goal_sha256","c"*64),("model_revision",2),("agent_revision",1),
                            ("model","other@"+ "b"*64),("agent","planner"),("skill","normalize@1")):
            with self.assertRaises(PermissionError):
                require_permission(self.g,key,{**bound,field:value})
        with self.assertRaises(PermissionError):
            issue_permission(self.g,self.bind("normalize@1"))
        with self.assertRaises(ValueError):
            issue_permission(self.g,original)
        other=RuntimeGuardian(self.path,Policy(allowed=ACTIONS))
        self.assertEqual(list_permissions(other),[])
        with self.assertRaises(PermissionError):
            require_permission(other,key,{**bound,"guardian_instance":other.instance})
        self.assertTrue(revoke_permission(self.g,key))
        self.assertFalse(revoke_permission(self.g,key))
        with self.assertRaises(PermissionError):
            require_permission(self.g,key,bound)
        key=issue_permission(self.g,self.bind())
        self.g.set_stopped(True)
        self.assertEqual(list_permissions(self.g),[])
        self.g.set_stopped(False)
        with self.assertRaises(PermissionError):
            require_permission(self.g,key,{**bound,"guardian_epoch":self.g.epoch})
        self.assertTrue(self.g.audit(action="dot.permission.create"))
        self.assertTrue(self.g.audit(action="dot.permission.revoke"))

    def test_standing_permission_revocation_at_execution_boundary(self):
        original=self.bind()
        key=issue_permission(self.g,original)
        bound={**original,"permission_id":key}
        task=self.store.submit_dot("reviewer",GOAL,bound)
        check_binding(self.g,self.store,task["id"],task,bound,None,None,check_model=False)
        revoke_permission(self.g,key)
        with self.assertRaises(PermissionError):
            check_binding(self.g,self.store,task["id"],task,bound,None,None,check_model=False)

    def test_v20_migration_retains_ordinary_queue_and_rejects_incompatible_table(self):
        ordinary=self.store.submit("reviewer","Existing task")
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DROP TABLE agent_dot_bindings")
            db.execute("UPDATE schema_version SET version=20")
        initialize_schema(self.path)
        check_schema(self.path)
        self.assertEqual(AgentTasks(self.path).get(ordinary["id"]),ordinary)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("DROP TABLE agent_dot_bindings")
            db.execute("CREATE TABLE agent_dot_bindings (bad TEXT)")
            db.execute("UPDATE schema_version SET version=20")
        before=self.path.read_bytes()
        with self.assertRaises(ValueError):
            initialize_schema(self.path)
        self.assertEqual(self.path.read_bytes(),before)


class DotPlanningTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store,self.g=fixture(Path(self.tmp.name)/"nexus.db")

    async def run_case(self, mode):
        import httpx
        from nexus import agent_planning as planning
        skill="normalize@1" if mode in ("skill","wrong_skill") else None
        binding=binding_for(self.g,receipt(self.g,skill),"b"*32)
        task=self.store.submit_dot("reviewer",GOAL,binding)["id"]
        from types import SimpleNamespace
        profile={"name":NAME}
        row={"identity":MODEL,"profile":profile,"revision":1}
        catalog=SimpleNamespace(list=lambda _: [dict(row)])
        skills=SimpleNamespace(discover=lambda _: [{"slug":"normalize","version":1},{"slug":"other","version":1}])
        calls=[]
        def handler(request):
            body=json.loads(request.content)
            calls.append(body)
            self.assertEqual(body["model"],NAME)
            offered=[t["function"]["name"] for t in body["tools"]]
            self.assertEqual(offered,["skill_run"] if skill and len(calls)==1 else [])
            if mode=="stop":
                self.g.set_stopped(True)
            if mode=="drift":
                row["revision"]=2
            if skill and len(calls)==1:
                slug="other" if mode=="wrong_skill" else "normalize"
                return httpx.Response(200,json={"model":NAME,"done":True,"message":{"tool_calls":[{"function":{"name":"skill_run",
                    "arguments":{"slug":slug,"version":1,"text":"Synthetic"}}}]}})
            return httpx.Response(200,json={"model":NAME,"done":True,"message":{"content":"Review candidate"}})

        async def select(*args,**kwargs):
            pin=kwargs.get("pinned",args[5] if len(args)>5 else None)
            self.assertEqual(pin,MODEL)
            return {"identity":MODEL,"profile":profile}

        dispatch=Mock(return_value={"text":"synthetic"})
        with patch("nexus.agent_planning.snapshot",return_value={"ram":{"available":4*1024**3}}), \
             patch("nexus.agent_planning.supports_local_attachment",new=AsyncMock(return_value=True)), \
             patch("nexus.model_router_execution.planning_selection",side_effect=select), \
             patch("nexus.agent_planning.dispatch",dispatch), \
             patch("nexus.agent_planning.client",side_effect=lambda: httpx.AsyncClient(
                 base_url="http://127.0.0.1:11434",transport=httpx.MockTransport(handler))):
            with self.assertRaises(PermissionError):
                await planning.execute(self.store,object(),self.g,task,NAME)
            self.assertEqual(calls,[])
            options=dict(catalog=catalog,dot_review=binding["review_id"])
            if mode in ("stop","drift","wrong_skill"):
                with self.assertRaises(PermissionError):
                    await planning.execute(self.store,object(),self.g,task,None,skills,**options)
                self.assertIsNone(self.store.get(task)["result"])
                dispatch.assert_not_called()
            else:
                result=await planning.execute(self.store,object(),self.g,task,None,skills,**options)
                self.assertEqual(result["state"],"completed")
                self.assertEqual(result["result"],"Review candidate")
                self.assertEqual(result["dot"]["model"],MODEL)
                self.assertEqual(len(calls),2 if skill else 1)
                if skill:
                    dispatch.assert_called_once()
                else:
                    dispatch.assert_not_called()

    async def test_exact_model_and_no_unselected_tools(self):
        await self.run_case("ok")

    async def test_exact_optional_skill_only(self):
        await self.run_case("skill")

    async def test_other_skill_denied(self):
        await self.run_case("wrong_skill")

    async def test_model_profile_drift_discards_response(self):
        await self.run_case("drift")

    async def test_stop_discards_response(self):
        await self.run_case("stop")


class DotRouteTests(IsolatedAsyncioTestCase):
    async def test_preview_dispatch_replay_and_confirmation_through_http(self):
        import httpx
        from fastapi import FastAPI
        from types import SimpleNamespace
        from nexus.agents_api import router
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"nexus.db"
            store,g=fixture(path)
            app=FastAPI()
            app.include_router(router)
            app.state.core=SimpleNamespace(guardian=g)
            app.state.agents=store
            app.state.memory=object()
            app.state.skills=None
            app.state.db=path
            profile={"name":NAME,"digest":"a"*64,"tasks":["planning"],"context_tokens":4096,
                     "quantization":"test","device":"cpu","ram_mib":128,"vram_mib":0,"quality":2,"latency":2}
            catalog=SimpleNamespace(list=lambda _: [{"identity":MODEL,"profile":profile,"revision":1}])
            installed=AsyncMock(return_value=[{"name":NAME,"digest":"a"*64}])
            provider=SimpleNamespace(installed=installed)
            ram={"available":4*1024**3,"total":8*1024**3}
            called=[]
            revoke_during=[]
            def handler(request):
                payload=json.loads(request.content)
                self.assertEqual(payload["model"],NAME)
                self.assertEqual(payload["tools"],[])
                called.append(payload)
                if revoke_during:
                    revoke_permission(g,revoke_during.pop())
                return httpx.Response(200,json={"model":NAME,"done":True,"message":{"content":"Validated candidate"}})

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
                    review=await client.post("/api/v1/agents/dots/preview",json=body)
                    self.assertEqual(review.status_code,200,review.text)
                    self.assertEqual(store.list(),[])
                    self.assertEqual(called,[])
                    dispatch={**body,"review_id":review.json()["review_id"]}
                    denied=await client.post("/api/v1/agents/dots/dispatch",json={**dispatch,"confirmed":False})
                    self.assertEqual(denied.status_code,403)
                    done=await client.post("/api/v1/agents/dots/dispatch",json=dispatch)
                    self.assertEqual(done.status_code,200,done.text)
                    self.assertEqual(done.json()["dot"]["model"],MODEL)
                    self.assertEqual(done.json()["result"],"Validated candidate")
                    self.assertEqual(len(called),1)
                    replay=await client.post("/api/v1/agents/dots/dispatch",json=dispatch)
                    self.assertEqual(replay.status_code,403)
                    self.assertEqual(len(store.list()),1)
                    self.assertEqual(len(called),1)
                    review=await client.post("/api/v1/agents/dots/preview",json=body)
                    always={**body,"review_id":review.json()["review_id"],"permission_mode":"always"}
                    from nexus.agent_budget import inference_slot
                    with inference_slot(path, chat=True):
                        busy=await client.post("/api/v1/agents/dots/dispatch",json=always)
                        self.assertEqual(busy.status_code,409)
                        self.assertEqual(len(g.audit(decision="deny", action="agents.budget.dot.busy")),1)
                        self.assertEqual((await client.get("/api/v1/agents/dots/permissions")).json(),[])
                        self.assertEqual(len(store.list()),1)
                        self.assertEqual(len(called),1)
                    done=await client.post("/api/v1/agents/dots/dispatch",json=always)
                    self.assertEqual(done.status_code,200,done.text)
                    permissions=await client.get("/api/v1/agents/dots/permissions")
                    self.assertEqual(permissions.status_code,200,permissions.text)
                    key=permissions.json()[0]["id"]
                    self.assertEqual(len(permissions.json()),1)
                    stale=await client.post("/api/v1/agents/dots/dispatch",json=always)
                    self.assertEqual(stale.status_code,403)
                    changed={**body,"goal":GOAL+" outro"}
                    review=await client.post("/api/v1/agents/dots/preview",json=changed)
                    denied=await client.post("/api/v1/agents/dots/dispatch",json={**changed,"review_id":review.json()["review_id"],"permission_mode":"saved","permission_id":key})
                    self.assertEqual(denied.status_code,403)
                    review=await client.post("/api/v1/agents/dots/preview",json=body)
                    saved={**body,"review_id":review.json()["review_id"],"permission_mode":"saved","permission_id":key}
                    done=await client.post("/api/v1/agents/dots/dispatch",json=saved)
                    self.assertEqual(done.status_code,200,done.text)
                    self.assertEqual(len(called),3)
                    revoked=await client.post(f"/api/v1/agents/dots/permissions/{key}/revoke",json={"confirmed":False})
                    self.assertEqual(revoked.status_code,403)
                    revoked=await client.post(f"/api/v1/agents/dots/permissions/{key}/revoke",json={"confirmed":True})
                    self.assertEqual(revoked.status_code,200)
                    review=await client.post("/api/v1/agents/dots/preview",json=body)
                    denied=await client.post("/api/v1/agents/dots/dispatch",json={**saved,"review_id":review.json()["review_id"]})
                    self.assertEqual(denied.status_code,403)
                    self.assertEqual(len(called),3)
                    self.assertEqual(len(store.list()),3)
                    review=await client.post("/api/v1/agents/dots/preview",json=body)
                    done=await client.post("/api/v1/agents/dots/dispatch",json={**always,"review_id":review.json()["review_id"]})
                    self.assertEqual(done.status_code,200,done.text)
                    key=(await client.get("/api/v1/agents/dots/permissions")).json()[0]["id"]
                    revoke_during.append(key)
                    review=await client.post("/api/v1/agents/dots/preview",json=body)
                    denied=await client.post("/api/v1/agents/dots/dispatch",json={**saved,"review_id":review.json()["review_id"],"permission_id":key})
                    self.assertEqual(denied.status_code,403,denied.text)
                    self.assertEqual(len(called),5)
                    self.assertEqual(len([row for row in store.list() if row["state"]=="completed"]),4)
                    self.assertTrue(all(row["result"] is None for row in store.list() if row["state"]!="completed"))
