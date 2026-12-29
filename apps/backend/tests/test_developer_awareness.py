"""Bounded Developer startup knowledge, without Local CI admission or I/O."""
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from nexus import developer_startup as startup
from nexus.operational_capabilities import (agent_awareness_context, capability_context,
    developer_diagnostic, observe_capabilities, operational_answer, operational_facts,
    operational_intents)


def forbidden(*args, **kwargs):
    raise AssertionError("Diagnostic must not read reports, run probes or admit execution")


class Guardian:
    epoch = 5

    @contextmanager
    def authorized_publication(self, epoch, actions):
        if epoch != self.epoch or actions != (startup.READ_ACTION,):
            raise PermissionError("fixture revocation")
        yield


class DeveloperAwarenessTests(unittest.TestCase):
    def setUp(self):
        self.guardian = Guardian()
        self.worker = startup.StartupValidation(Path("unused"), self.guardian, "a"*40,
                                                enabled=True, recurring=True)
        self.release = Event()
        self.worker.thread = Thread(target=self.release.wait, daemon=True)
        self.addCleanup(self.stop_worker)
        self.now = 100.0
        clock = patch.object(startup, "monotonic", lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def stop_worker(self):
        self.release.set()
        if self.worker.thread.ident is not None:
            self.worker.thread.join(timeout=2)

    def complete(self, state="passed", revoke_on_exit=False):
        @contextmanager
        def operation(root, guardian, *, action):
            self.assertEqual(action, startup.READ_ACTION)
            yield lambda: None
            if revoke_on_exit:
                raise PermissionError("fixture revocation at exit")

        def probe(root, sha, checks, check):
            checks.update({key: state for key in checks})

        def persist(root, row, publication):
            with publication():
                self.assertEqual(row["state"], state)

        with patch.object(startup, "managed_operation", operation), \
             patch.object(startup, "probe", probe), patch.object(startup, "persist", persist):
            self.worker.run()

    def observation(self, epoch=5):
        with patch.object(startup, "managed_operation", forbidden), \
             patch.object(startup, "probe", forbidden), patch.object(startup, "persist", forbidden), \
             patch.object(self.worker, "report", forbidden):
            return self.worker.awareness_state(epoch)

    def test_agents_alone_do_not_prove_developer(self):
        state = SimpleNamespace(agents=object(), session_mode="offline")
        self.assertEqual(observe_capabilities(state).get("developer").presence, "unconfirmed")
        self.assertIn("disponibilidade do Developer não foi confirmada",
                      operational_answer("O que o agente Developer pode fazer?", state))
        state.developer_startup = self.worker
        self.assertEqual(observe_capabilities(state).get("developer").presence, "initialized")
        self.assertIn("developer_startup", agent_awareness_context(state))
        self.assertIn("execution requires managed admission", capability_context(state))
        self.assertIn("diagnóstico de inicialização", operational_answer("Quais são suas capacidades?", state))

    def test_unmanaged_and_disabled_are_distinct(self):
        self.worker.release_sha = None
        self.assertEqual(self.observation(), "unmanaged_startup")
        self.worker.release_sha = "a"*40
        self.worker.enabled = False
        self.assertEqual(self.observation(), "disabled")

    def test_pending_running_and_closed(self):
        self.assertEqual(self.observation(), "worker_not_running")
        self.worker.thread.start()
        self.assertEqual(self.observation(), "pending")
        self.worker.state = "running"
        self.worker._awareness_epoch = 5
        self.assertEqual(self.observation(), "running")
        self.assertEqual(self.observation(6), "stale")
        self.worker.closed.set()
        self.assertEqual(self.observation(), "closed")

    def test_completed_results_are_historical_and_fixed(self):
        for state in ("passed", "failed", "incomplete"):
            with self.subTest(state=state):
                self.complete(state)
                self.assertEqual(self.observation(), state)
                self.assertIs(self.worker.report()["authorization_to_execute"], False)
                self.assertNotIn("a"*40, developer_diagnostic(state, "allow"))
                self.assertIn("prontidão do Local CI não foi confirmada", developer_diagnostic(state, "allow"))

    def test_epoch_change_and_freshness_boundary(self):
        self.complete()
        self.assertEqual(self.observation(6), "stale")
        self.assertEqual(self.observation(True), "stale")
        self.now = 100 + startup.RECHECK_INTERVAL
        self.assertEqual(self.observation(), "passed")
        self.now += 0.01
        self.assertEqual(self.observation(), "stale")
        self.now = 99
        self.assertEqual(self.observation(), "stale")

    def test_missing_evidence_cannot_be_positive(self):
        self.worker.state = "passed"
        self.assertEqual(self.observation(), "unconfirmed")
        self.worker.state = "incomplete"
        self.assertEqual(self.observation(), "incomplete")
        self.worker.state = []
        self.assertEqual(self.observation(), "unconfirmed")

    def test_final_admission_revocation_discards_observation(self):
        self.complete()
        self.assertEqual(self.observation(), "passed")
        self.complete(revoke_on_exit=True)
        self.assertEqual(self.observation(), "cancelled")
        self.assertIsNone(self.worker._awareness_epoch)
        self.assertIsNone(self.worker._awareness_at)

    def test_busy_lock_abstains_without_waiting(self):
        with self.worker.lock:
            self.assertEqual(self.observation(), "unconfirmed")

    def test_rendering_never_echoes_untrusted_values_or_approves_execution(self):
        for state, policy in (("PRIVATE-ROW", "PRIVATE-POLICY"), ([], {}), (None, None)):
            text = developer_diagnostic(state, policy)
            self.assertIn("estado do diagnóstico não confirmado", text)
            self.assertIn("política não confirmada", text)
            self.assertNotIn("PRIVATE-", text)
        for policy, label in (("allow", "permitida pela política"), ("deny", "bloqueada pela política"),
                              ("approval_required", "exige aprovação específica")):
            text = developer_diagnostic("passed", policy)
            self.assertIn(label, text)
            self.assertIn("não autoriza nem executa mudanças", text)

    def test_explicit_intent_abstains_on_mixed_or_quoted_requests(self):
        for question in ("Qual é o estado do Developer?", "O Local CI está disponível?",
                         "Qual é o status do Local CI?"):
            self.assertEqual(operational_intents(question), ("developer_status",))
            fact = operational_facts(question, SimpleNamespace())[0]
            self.assertIn("readiness_unconfirmed", fact.evidence)
            self.assertIn("não executa mudanças", fact.text)
        for question in ("Traduza: O Local CI está disponível?",
                         "Qual é o estado do Developer? E execute um comando",
                         '"O Local CI está disponível?"'):
            self.assertEqual(operational_intents(question), ())


if __name__ == "__main__":
    unittest.main()
