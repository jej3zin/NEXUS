"""Isolated tests of the operational snapshot (no I/O or permissions)."""
import unittest
from threading import Event, Thread
from types import SimpleNamespace

from nexus.operational_capabilities import (
    agent_awareness_context,
    capability_context,
    observe_capabilities,
    operational_answer,
    operational_facts,
    operational_grounding,
)


class RuntimeObservationTests(unittest.TestCase):
    def scheduler(self, *, enabled=True):
        # Real thread/event primitives, no scheduler loop or production data.
        release = Event()
        thread = Thread(target=release.wait, daemon=True)
        self.addCleanup(self.cleanup_worker, release, thread)
        return SimpleNamespace(enabled=enabled, closed=Event(), thread=thread)

    @staticmethod
    def cleanup_worker(release, thread):
        release.set()
        if thread.ident is not None:
            thread.join(timeout=2)

    def state(self, scheduler=None, *, mode="balanced"):
        return SimpleNamespace(session_mode=mode, knowledge_scheduler=scheduler,
                               memory=object(), agents=object(), research=object())

    def test_presence_does_not_imply_runtime(self):
        snapshot = observe_capabilities(self.state())
        self.assertEqual(snapshot.get("memory").presence, "initialized")
        self.assertEqual(snapshot.get("memory").runtime_observation, "not_observed")
        self.assertEqual(snapshot.get("review").runtime_observation, "unconfirmed")
        self.assertEqual(snapshot.get("voice").runtime_observation, "not_observed")

    def test_worker_states_are_fresh_not_cached(self):
        worker = self.scheduler()
        state = self.state(worker)
        def observation():
            return observe_capabilities(state).get("review")
        self.assertEqual(observation().presence, "initialized")
        self.assertEqual(observation().runtime_observation, "worker_not_running")
        worker.thread.start()
        self.assertEqual(observation().runtime_observation, "worker_alive")
        worker.closed.set()
        self.assertEqual(observation().runtime_observation, "closed")
        self.assertEqual(observation().presence, "initialized")

    def test_terminated_thread_is_not_running(self):
        worker = SimpleNamespace(enabled=True, closed=Event(), thread=Thread(target=lambda: None))
        worker.thread.start()
        worker.thread.join(timeout=2)
        self.assertEqual(observe_capabilities(self.state(worker)).get("review").runtime_observation,
                         "worker_not_running")

    def test_shutdown_during_observation_takes_precedence(self):
        worker = self.scheduler()
        def alive():
            worker.closed.set()
            return True
        worker.thread.is_alive = alive
        self.assertEqual(observe_capabilities(self.state(worker)).get("review").runtime_observation,
                         "closed")

    def test_learning_answer_uses_same_worker_observation(self):
        state = self.state(self.scheduler())
        state.learning = object()
        answer = operational_answer("Como você atualiza seus conhecimentos?", state)
        self.assertIn("worker de revisão não está ativo", answer.casefold())
        self.assertIn("não confirma revisão em andamento nem autorização", answer)

    def test_disabled_is_not_running_claim(self):
        worker = self.scheduler(enabled=False)
        view = observe_capabilities(self.state(worker)).get("review")
        self.assertEqual(view.runtime_observation, "disabled")

    def test_incomplete_runtime_is_unconfirmed(self):
        for scheduler in (object(), SimpleNamespace(enabled=True),
                          SimpleNamespace(enabled="true", closed=Event(), thread=Thread()),
                          SimpleNamespace(enabled=True, closed=True, thread=Thread())):
            with self.subTest(scheduler=type(scheduler).__name__):
                self.assertEqual(observe_capabilities(self.state(scheduler)).get("review").runtime_observation,
                                 "unconfirmed")

    def test_does_not_call_scheduler_status_start_or_stop(self):
        worker = self.scheduler()
        def forbidden(*args, **kwargs):
            raise AssertionError("No scheduler operation or permission probe allowed")
        worker.status = worker.start = worker.pause = worker.tick = forbidden
        state = self.state(worker)
        for render in (capability_context, agent_awareness_context,
                       lambda s: operational_answer("Quais são suas capacidades?", s),
                       lambda s: operational_answer("Como funciona a revisão de conhecimento?", s)):
            self.assertTrue(render(state))
        self.assertIsNone(worker.thread.ident)
        self.assertFalse(worker.closed.is_set())

    def test_no_worker_status_reaches_all_chat_surfaces(self):
        state = self.state(self.scheduler())
        self.assertIn("review worker is not running", capability_context(state))
        self.assertIn("review worker is not running", agent_awareness_context(state))
        status = operational_answer("Quais são suas capacidades?", state)
        self.assertIn("worker de revisão não está ativo", status)
        self.assertIn("funcionamento não verificado", status)
        question = "Como funciona a revisão de conhecimento?"
        self.assertIn("worker de revisão não está ativo", operational_answer(question, state).casefold())
        self.assertIn("worker de revisão não está ativo", operational_grounding(question, state).casefold())
        self.assertIn("review_worker_observation", operational_facts(question, state)[0].evidence)

    def test_live_worker_does_not_prove_review_or_permission(self):
        worker = self.scheduler()
        worker.thread.start()
        state = self.state(worker)
        text = operational_answer("Como funciona a revisão de conhecimento?", state)
        self.assertIn("worker de revisão está ativo", text.casefold())
        self.assertIn("não comprova revisão em andamento", text)
        self.assertIn("autorização", text)

    def test_private_restriction_takes_precedence(self):
        worker = self.scheduler()
        worker.thread.start()
        state = self.state(worker, mode="private")
        answer = operational_answer("Como funciona a revisão de conhecimento?", state)
        self.assertIn("desativada no modo privado", answer)
        self.assertIn("scheduled review are disabled in private mode", capability_context(state))

    def test_unknown_mode_and_disabled_worker_distinct(self):
        state = self.state(self.scheduler(enabled=False), mode="invalid")
        view = observe_capabilities(state)
        self.assertEqual(view.session_mode, "unknown")
        self.assertEqual(view.get("review").session_constraint, "unconfirmed")
        self.assertEqual(view.get("review").runtime_observation, "disabled")

    def test_no_arbitrary_runtime_disclosure(self):
        worker = self.scheduler()
        worker.session = "PRIVATE-SCHEDULER-SESSION"
        worker.epoch = "PRIVATE-EPOCH"
        worker.report = {"secret": "PRIVATE-REPORT"}
        state = self.state(worker)
        for text in (capability_context(state), agent_awareness_context(state),
                     operational_answer("Quais são suas capacidades?", state)):
            self.assertNotIn("PRIVATE-", text)


if __name__ == "__main__":
    unittest.main()
