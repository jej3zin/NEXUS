"""Project-linked Dot proposals, real SQLite and Guardian; no model execution."""
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase

from nexus.agents import AgentTasks
from nexus.dot_dispatch import ReviewBook, binding_for, check_binding, issue_permission, validate_binding
from nexus.guardian import RuntimeGuardian, Policy
from nexus.project_dot import require_intent
from nexus.projects import ProjectStore


MODEL = "local:test@" + "a" * 64
ACTIONS = frozenset({"projects.read", "projects.propose", "projects.review", "projects.control",
                     "projects.run", "agents.read", "agents.write", "agents.run", "models.read",
                     "resources.read", "chat.generate", "guardian.stop", "guardian.resume"})


class ProjectDotTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "fixture.db"
        sqlite3.connect(path).close()
        self.g = RuntimeGuardian(path, Policy(allowed=ACTIONS))
        self.projects = ProjectStore(path)
        self.agents = AgentTasks(path)
        tasks = [{"key":"prepare","title":"Prepare","acceptance":"Checked","depends_on":[],
                  "kind":"manual","arguments":{}},
                 {"key":"review","title":"Review","acceptance":"Checked","depends_on":["prepare"],
                  "kind":"agent","arguments":{"role":"reviewer","goal":"Review synthetic scope"}}]
        self.project = self.projects.create(self.g, "Private project objective", tasks)["id"]
        self.projects.transition(self.g, self.project, "approve", True)
        self.assertNotIn("dot_handoff", self.projects.get(self.g, self.project)["coordination"]["tasks"][1])
        self.projects.finish(self.g, self.project, "prepare", "Private acceptance note", True)
        self.proposal = self.projects.get(self.g, self.project)["coordination"]["tasks"][1]["dot_handoff"]
        self.ref = self.proposal["project_ref"]
        self.goal = self.proposal["goal"]

    def receipt(self):
        return {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,
                "goal_sha256":sha256(self.goal.encode()).hexdigest(),"agent_revision":0,"model_revision":1,
                "guardian_epoch":self.g.epoch,"review_only":True,"authorization_to_execute":False,
                "queued":False,"inference_executed":False}

    def binding(self):
        return binding_for(self.g, self.receipt(), "b"*32, project_ref=self.ref)

    def test_preview_is_read_only_and_minimizes_data(self):
        self.assertFalse(self.proposal["authorization_to_execute"])
        self.assertNotIn("Private project objective", self.goal)
        self.assertNotIn("Private acceptance note", self.goal)
        with closing(self.agents.connect()) as db:
            db.execute("BEGIN")
            self.assertEqual(require_intent(db,self.ref,"reviewer",self.goal),self.proposal)
            with self.assertRaises(PermissionError):
                require_intent(db,self.ref,"planner",self.goal)
            with self.assertRaises(PermissionError):
                require_intent(db,self.ref,"reviewer",self.goal+" changed")
        self.assertEqual(self.agents.list(),[])
        self.assertEqual(self.projects.get(self.g,self.project)["attempts_used"],0)

    def test_review_context_cannot_be_removed_or_replayed(self):
        book = ReviewBook()
        args = {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,"goal":self.goal}
        reviewed = book.issue(self.g,self.receipt(),project_ref=self.ref)
        with self.assertRaises(PermissionError):
            book.consume(self.g,reviewed["review_id"],**args)
        with self.assertRaises(PermissionError):
            book.consume(self.g,reviewed["review_id"],project_ref=self.ref,**args)
        reviewed = book.issue(self.g,self.receipt(),project_ref=self.ref)
        self.assertEqual(book.consume(self.g,reviewed["review_id"],project_ref=self.ref,**args),self.receipt())
        with self.assertRaises(PermissionError):
            book.consume(self.g,reviewed["review_id"],project_ref=self.ref,**args)

    def test_one_task_only_and_stale_queue_denial(self):
        binding = self.binding()
        with self.assertRaises(PermissionError):
            issue_permission(self.g,binding)
        with self.assertRaises(ValueError):
            validate_binding({**binding,"permission_id":"e"*32})
        with self.assertRaises(ValueError):
            validate_binding({**binding,"skill":"normalize@1"})
        self.projects.transition(self.g,self.project,"pause",True)
        with self.assertRaises(PermissionError):
            self.agents.submit_dot("reviewer",self.goal,binding)
        self.assertEqual(self.agents.list(),[])

    def test_project_changes_deny_admission_and_final_publication(self):
        binding = self.binding()
        queued = self.agents.submit_dot("reviewer",self.goal,binding)
        ident = queued["id"]
        self.assertEqual(queued["dot"]["project_ref"],self.ref)
        check_binding(self.g,self.agents,ident,queued,binding,None,None,check_model=False)
        self.assertTrue(self.agents.transition(ident,"queued","running",dot_review=binding["review_id"]))
        self.projects.transition(self.g,self.project,"pause",True)
        with self.assertRaises(PermissionError):
            check_binding(self.g,self.agents,ident,self.agents.get(ident),binding,None,None,check_model=False)
        with self.assertRaises(PermissionError):
            self.agents.transition(ident,"running","completed","Result",dot_review=binding["review_id"])
        self.assertIsNone(self.agents.get(ident)["result"])
        self.assertEqual(self.projects.get(self.g,self.project)["attempts_used"],0)

    def test_finished_dot_never_accepts_project_result(self):
        binding = self.binding()
        task = self.agents.submit_dot("reviewer",self.goal,binding)
        ident = task["id"]
        self.assertTrue(self.agents.transition(ident,"queued","running",dot_review=binding["review_id"]))
        self.assertTrue(self.agents.transition(ident,"running","completed","Synthetic proposal",dot_review=binding["review_id"]))
        self.assertEqual(self.agents.get(ident)["dot"]["project_ref"],self.ref)
        state = self.projects.get(self.g,self.project)
        self.assertEqual(state["tasks"][1]["state"],"pending")
        self.assertEqual(state["attempts_used"],0)
        self.assertEqual(state["completed"],1)

    def test_guardian_stop_rejects_project_dot(self):
        binding = self.binding()
        task = self.agents.submit_dot("reviewer",self.goal,binding)
        self.g.set_stopped(True)
        self.g.set_stopped(False)
        with self.assertRaises(PermissionError):
            check_binding(self.g,self.agents,task["id"],task,binding,None,None,check_model=False)


from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
import json
from types import SimpleNamespace


class ProjectDotHttpTests(IsolatedAsyncioTestCase):
    async def test_consent_dispatch_and_drift_through_http(self):
        import httpx
        from fastapi import FastAPI
        from nexus.agents_api import router
        fixture = ProjectDotTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        g, agents, projects = fixture.g, fixture.agents, fixture.projects
        app = FastAPI()
        app.include_router(router)
        app.state.core = SimpleNamespace(guardian=g)
        app.state.agents = agents
        app.state.memory = object()
        app.state.skills = None
        app.state.db = agents.path
        profile = {"name":"local:test","digest":"a"*64,"tasks":["planning"],"context_tokens":4096,
                   "quantization":"test","device":"cpu","ram_mib":128,"vram_mib":0,"quality":2,"latency":2}
        catalog = SimpleNamespace(list=lambda _: [{"identity":MODEL,"profile":profile,"revision":1}])
        provider = SimpleNamespace(installed=AsyncMock(return_value=[{"name":"local:test","digest":"a"*64}]))
        ram = {"available":4*1024**3,"total":8*1024**3}
        calls = []
        drift = False

        def handler(request):
            payload = json.loads(request.content)
            self.assertEqual(payload["model"], "local:test")
            self.assertEqual(payload["tools"], [])
            calls.append(payload)
            if drift:
                projects.transition(g,fixture.project,"pause",True)
            return httpx.Response(200,json={"model":"local:test","done":True,
                                           "message":{"content":"Synthetic proposal"}})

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
                path = "/api/v1/agents/dots/"
                body = {"agent":"reviewer","provider":"ollama","model":MODEL,"skill":None,
                        "goal":fixture.goal,"confirmed":True,"project_ref":fixture.ref}
                reply = await client.post(path+"preview",json=body)
                self.assertEqual(reply.status_code,200,reply.text)
                self.assertEqual(calls,[])
                self.assertEqual(agents.list(),[])
                dispatch = {**body,"review_id":reply.json()["review_id"]}
                denied = await client.post(path+"dispatch",json={**dispatch,"permission_mode":"always"})
                self.assertEqual(denied.status_code,403,denied.text)
                denied = await client.post(path+"dispatch",json={k:v for k,v in dispatch.items() if k!="project_ref"})
                self.assertEqual(denied.status_code,403,denied.text)
                self.assertEqual(agents.list(),[])
                reply = await client.post(path+"preview",json=body)
                self.assertEqual(reply.status_code,200,reply.text)
                dispatch["review_id"] = reply.json()["review_id"]
                done = await client.post(path+"dispatch",json=dispatch)
                self.assertEqual(done.status_code,200,done.text)
                self.assertEqual(done.json()["dot"]["project_ref"],fixture.ref)
                self.assertEqual(done.json()["result"],"Synthetic proposal")
                self.assertEqual(projects.get(g,fixture.project)["attempts_used"],0)
                reply = await client.post(path+"preview",json=body)
                self.assertEqual(reply.status_code,200,reply.text)
                dispatch["review_id"] = reply.json()["review_id"]
                drift = True
                denied = await client.post(path+"dispatch",json=dispatch)
                self.assertEqual(denied.status_code,403,denied.text)
                self.assertEqual(len(calls),2)
                self.assertEqual(agents.list()[0]["state"],"failed")
                self.assertIsNone(agents.list()[0]["result"])
                self.assertEqual(projects.get(g,fixture.project)["attempts_used"],0)
