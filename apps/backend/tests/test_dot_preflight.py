"""Synthetic preview only: catalog reads, never generation or queue mutation."""
from contextlib import nullcontext
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch, Mock

from nexus.dot_preflight import preview

MODEL = "local:test@" + "a" * 64
PROFILE = {"name": "local:test", "digest": "a" * 64, "tasks": ["planning"],
           "context_tokens": 4096, "quantization": "test", "device": "cpu",
           "ram_mib": 128, "vram_mib": 0, "quality": 2, "latency": 2}


class DotPreviewTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.g = SimpleNamespace(epoch=0, lock=nullcontext(), require=Mock(), status=lambda: {"stopped": False})
        self.control = SimpleNamespace(ticket=lambda _: 1, profile=lambda _: deepcopy({
            "revision": 1, "profile": {"model": None, "tools": ["skill_run"], "max_tool_calls": 1,
                                       "minimum_available_ram_mib": 512, "context_tokens": 1024}}))
        self.row = {"identity": MODEL, "profile": deepcopy(PROFILE), "revision": 2}
        self.catalog = SimpleNamespace(list=lambda _: [deepcopy(self.row)])
        self.skills = SimpleNamespace(discover=lambda _: [{"slug": "normalize", "version": 1}])
        self.installed = [{"name": "local:test", "digest": "a" * 64}]
        self.goal = "Revisar um exemplo sintético"
        self.args = dict(agent="reviewer", provider_name="ollama", model=MODEL, skill="normalize@1", goal=self.goal)

    async def call(self, change=lambda: None):
        async def installed():
            change()
            return deepcopy(self.installed)
        with patch("nexus.dot_preflight.snapshot", return_value={}), \
             patch("nexus.dot_preflight.admission_ram", return_value={"available": 4 * 1024**3}), \
             patch("nexus.dot_preflight.hardware_budget", return_value={"ram_mib": 3500, "vram_mib": None}), \
             patch("nexus.dot_preflight.gpu_snapshot", return_value=[]):
            return await preview(self.g, self.control, self.catalog, SimpleNamespace(installed=installed),
                                 self.skills, Path("/unused"), **self.args)

    async def test_exact_preview_never_authorizes_or_queues(self):
        result = await self.call()
        self.assertEqual(result, {
            "agent": "reviewer", "provider": "ollama", "model": MODEL, "skill": "normalize@1",
            "goal_sha256": sha256(self.goal.encode()).hexdigest(), "agent_revision": 1,
            "model_revision": 2, "guardian_epoch": 0, "review_only": True,
            "authorization_to_execute": False, "queued": False, "inference_executed": False})
        self.g.require.assert_any_call("agents.run")
        self.g.require.assert_any_call("skills.run")

    async def test_stop_revision_model_and_skill_drift_fail_closed(self):
        with self.assertRaises(PermissionError):
            await self.call(lambda: setattr(self.g, "epoch", 1))
        with self.assertRaises(PermissionError):
            await self.call(lambda: self.row.update(revision=3))
        with self.assertRaises(ValueError):
            await self.call(lambda: self.installed[0].update(digest="b"*64))
        self.installed[0]["digest"] = "a"*64
        with self.assertRaises(ValueError):
            await self.call(lambda: setattr(self.skills, "discover", lambda _: []))

    async def test_no_fallback_and_invalid_targets_denied(self):
        self.g.require.side_effect = PermissionError("denied")
        with self.assertRaises(PermissionError):
            await self.call()
        self.g.require.side_effect = None
        self.args["agent"] = "developer"
        with self.assertRaises(ValueError):
            await self.call()
        self.args["agent"] = "reviewer"
        self.args["goal"] = "  "
        with self.assertRaises(ValueError):
            await self.call()
