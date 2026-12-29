"""Coarse operational monitor evidence, independent of collection and metrics."""
from pathlib import Path
from threading import Event, RLock, Thread
from types import SimpleNamespace
import unittest

from nexus.guardian import Policy
from nexus.operational_capabilities import monitor_diagnostic
from nexus.operational_monitor import MAX_GAP, OperationalMonitor, Sample


def forbidden(*args, **kwargs):
    raise AssertionError("Unexpected collection, report or persistence")


class Guardian:
    def __init__(self):
        self.lock = RLock()
        self.epoch = 1
        self.stopped = False
        self.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))

    def status(self):
        return {"stopped": self.stopped}


class MonitorAwarenessTests(unittest.TestCase):
    def setUp(self):
        self.guardian = Guardian()
        self.now = 100
        self.monitor = OperationalMonitor(Path("unused"), self.guardian, forbidden,
                                          collector=forbidden, clock=lambda: self.now)
        self.monitor.epoch = self.guardian.epoch
        self.release = Event()
        self.monitor.thread = Thread(target=self.release.wait, daemon=True)
        self.monitor.report = forbidden
        self.monitor.history_report = forbidden
        self.monitor.investigation_report = forbidden
        self.monitor.trends.report = forbidden
        self.addCleanup(self.stop_worker)

    def stop_worker(self):
        self.release.set()
        if self.monitor.thread.ident is not None:
            self.monitor.thread.join(timeout=2)

    def test_worker_is_not_availability(self):
        self.assertEqual(self.monitor.awareness_state(), "worker_not_running")
        self.monitor.thread.start()
        self.assertEqual(self.monitor.awareness_state(), "warming_up")
        self.stop_worker()
        self.assertEqual(self.monitor.awareness_state(), "worker_not_running")

    def test_disabled_and_closed(self):
        self.monitor.enabled = False
        self.assertEqual(self.monitor.awareness_state(), "disabled")
        self.monitor.enabled = True
        self.monitor.closed.set()
        self.assertEqual(self.monitor.awareness_state(), "closed")

    def test_freshness_boundary_and_clock_reversal(self):
        self.monitor.thread.start()
        # Only timestamp is exposed to the freshness calculation. No metric
        # fields, signal names, session ids or history are necessary.
        self.monitor.trends.samples.append(SimpleNamespace(at=100))
        for now, expected in ((100, "fresh"), (100+MAX_GAP, "fresh"),
                              (101+MAX_GAP, "stale"), (99, "stale")):
            with self.subTest(now=now):
                self.now = now
                self.assertEqual(self.monitor.awareness_state(), expected)

    def test_epoch_change_prevents_old_evidence(self):
        self.monitor.thread.start()
        self.monitor.trends.samples.append(SimpleNamespace(at=100))
        self.guardian.epoch += 1
        self.assertEqual(self.monitor.awareness_state(), "warming_up")

    def test_unavailable_is_not_fresh(self):
        self.monitor.thread.start()
        self.monitor.trends.samples.append(SimpleNamespace(at=100))
        self.monitor.unavailable = True
        self.assertEqual(self.monitor.awareness_state(), "unavailable")

    def test_revoked_observation_never_reads_samples(self):
        self.monitor.trends.freshness = forbidden
        for actions in (set(), {"resources.read"}, {"linux.diagnostics.read"}):
            with self.subTest(actions=actions):
                self.guardian.policy = Policy(allowed=frozenset(actions))
                with self.assertRaises(PermissionError):
                    self.monitor.awareness_state()
        self.guardian.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))
        self.guardian.policy = Policy(allowed=self.guardian.policy.allowed,
                                      approval_required=frozenset({"resources.read"}))
        with self.assertRaises(PermissionError):
            self.monitor.awareness_state()
        self.guardian.policy = Policy(allowed=frozenset({"resources.read", "linux.diagnostics.read"}))
        self.guardian.stopped = True
        with self.assertRaises(PermissionError):
            self.monitor.awareness_state()

    def test_contended_monitor_never_waits(self):
        with self.monitor.lock:
            self.assertEqual(self.monitor.awareness_state(), "unconfirmed")

    def test_shutdown_during_observation(self):
        self.monitor.thread.start()
        def clock():
            self.monitor.closed.set()
            return 100
        self.monitor.clock = clock
        self.monitor.trends.samples.append(SimpleNamespace(at=100))
        self.assertEqual(self.monitor.awareness_state(), "closed")

    def test_rendering_is_fixed_and_qualified(self):
        for state in ("disabled", "closed", "worker_not_running", "warming_up",
                      "unavailable", "fresh", "stale", "unconfirmed"):
            with self.subTest(state=state):
                self.assertIn("não confirma saúde integral", monitor_diagnostic(state))
        for value in ("PRIVATE-METRIC", {"sample": "PRIVATE-METRIC"}, None):
            result = monitor_diagnostic(value)
            self.assertIn("estado não confirmado", result)
            self.assertNotIn("PRIVATE-METRIC", result)

    def test_existing_report_keeps_full_contract(self):
        from nexus.operational_monitor import Trends
        trends = Trends()
        self.assertEqual(trends.report(100), {"state": "warming_up", "samples": 0,
                                             "signals": [], "latest": None})
        sample = Sample(100, 1, 2, 3, 4, 5, 6, 7, 8, 9, None, "ok")
        trends.samples.append(sample)
        fresh = trends.report(100+MAX_GAP)
        self.assertEqual(fresh["state"], "observing")
        self.assertEqual(fresh["latest"]["rss_bytes"], 3)
        trends.active.add("review")
        self.assertEqual(trends.report(100)["state"], "needs_review")
        self.assertIsNone(trends.report(101+MAX_GAP)["latest"])


if __name__ == "__main__":
    unittest.main()
