"""Synthetic, offline checks of the existing Local CI cycle's durable receipts."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[3] / "scripts/local-ci/development-cycle.py"
SPEC = importlib.util.spec_from_file_location("development_receipt_integrity", SOURCE)
cycle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cycle)

BASE, FIRST, SECOND, TRUSTED = (ch * 40 for ch in "abcd")
HASH = "e" * 64


def outcome(head, state):
    result = {"head_sha": head, "state": state,
              "failed_check": "backend" if state == "check_failed" else None,
              "artifact": None, "report_sha256": cycle.digest(head.encode()),
              "service_unit": "nexus-validation-" + head[:32] + ".service"}
    if state == "check_failed":
        result["exit_code"] = 1
    elif state == "validated":
        result["artifact"] = {"format": "nexus-local-release-v1", "name": head + "-" + "2" * 32,
                              "sha256": HASH, "packaged_health": True}
    return result


def change(directory, name, mode="bytes"):
    path = directory / name
    if mode == "delete":
        path.unlink()
    elif mode == "symlink":
        raw = path.read_bytes()
        path.unlink()
        other = directory / "replacement"
        other.write_bytes(raw)
        other.chmod(0o600)
        path.symlink_to(other)
    else:
        path.write_bytes(path.read_bytes() + b" ")


class ReceiptIntegrityTest(unittest.TestCase):
    def run_cycle(self, directory, heads, execute, *, confirm=lambda _: True, repair=None):
        return cycle.run_cycle(directory, BASE, heads, trusted_sha=TRUSTED,
                               manifest_sha=HASH, confirm=confirm, execute=execute,
                               check=lambda: None, repair=repair)

    def assert_not_final(self, directory):
        self.assertFalse((directory / "result.json").exists())
        self.assertFalse((directory / "learning-proposal.json").exists())

    def test_tampered_first_result_prevents_repair(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            real = cycle.publish
            calls = []
            def publish(d, name, record):
                digest = real(d, name, record)
                if name == "attempt-1-result.json":
                    change(d, name)
                return digest
            with patch.object(cycle, "publish", publish):
                with self.assertRaises(PermissionError):
                    self.run_cycle(directory, [FIRST], lambda head: outcome(head, "check_failed"),
                                   repair=lambda _: calls.append("repair") or SECOND)
            self.assertEqual(calls, [])
            self.assert_not_final(directory)
            self.assertFalse((directory / "repair-result.json").exists())

    def test_corrupted_receipts_block_all_single_attempt_terminal_states(self):
        for state in ("validated", "environment_or_export_blocked", "check_failed"):
            for mode in ("bytes", "delete", "symlink"):
                with self.subTest(state=state, mode=mode), tempfile.TemporaryDirectory() as root:
                    directory = Path(root)
                    real = cycle.publish
                    def publish(d, name, record):
                        digest = real(d, name, record)
                        if name == "attempt-1-result.json":
                            change(d, name, mode)
                        return digest
                    with patch.object(cycle, "publish", publish):
                        with self.assertRaises((PermissionError, OSError, ValueError)):
                            self.run_cycle(directory, [FIRST], lambda head: outcome(head, state))
                    self.assert_not_final(directory)

    def test_start_receipt_must_be_intact_before_execution(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            real = cycle.publish
            calls = []
            def publish(d, name, record):
                digest = real(d, name, record)
                if name == "attempt-1-started.json":
                    change(d, name)
                return digest
            with patch.object(cycle, "publish", publish):
                with self.assertRaises(PermissionError):
                    self.run_cycle(directory, [FIRST], lambda head: calls.append(head) or outcome(head, "validated"))
            self.assertEqual(calls, [])
            self.assert_not_final(directory)

    def test_confirmation_cannot_allow_or_cancel_with_tampered_previous_receipt(self):
        for decision in (True, False):
            with self.subTest(decision=decision), tempfile.TemporaryDirectory() as root:
                directory = Path(root)
                calls = []
                def confirm(request):
                    if request["attempt"] == 2:
                        change(directory, "attempt-1-result.json")
                        return decision
                    return True
                def execute(head):
                    calls.append(head)
                    return outcome(head, "check_failed" if head == FIRST else "validated")
                with self.assertRaises(PermissionError):
                    self.run_cycle(directory, [FIRST, SECOND], execute, confirm=confirm)
                self.assertEqual(calls, [FIRST])
                self.assertFalse((directory / "attempt-2-started.json").exists())
                self.assert_not_final(directory)

    def test_repair_callback_cannot_change_previous_receipt(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            calls = []
            def repair(_):
                change(directory, "attempt-1-result.json")
                return SECOND
            def execute(head):
                calls.append(head)
                return outcome(head, "check_failed" if head == FIRST else "validated")
            with self.assertRaises(PermissionError):
                self.run_cycle(directory, [FIRST], execute, repair=repair)
            self.assertEqual(calls, [FIRST])
            self.assertFalse((directory / "repair-result.json").exists())
            self.assert_not_final(directory)

    def test_corrupted_repair_receipt_blocks_next_attempt(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            real = cycle.publish
            calls = []
            def publish(d, name, record):
                digest = real(d, name, record)
                if name == "repair-result.json":
                    change(d, name)
                return digest
            def execute(head):
                calls.append(head)
                return outcome(head, "check_failed" if head == FIRST else "validated")
            with patch.object(cycle, "publish", publish):
                with self.assertRaises(PermissionError):
                    self.run_cycle(directory, [FIRST], execute, repair=lambda _: SECOND)
            self.assertEqual(calls, [FIRST])
            self.assert_not_final(directory)

    def test_corrupted_cycle_receipt_prevents_confirmation(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            real = cycle.publish
            calls = []
            def publish(d, name, record):
                digest = real(d, name, record)
                if name == "cycle.json":
                    change(d, name)
                return digest
            with patch.object(cycle, "publish", publish):
                with self.assertRaises(PermissionError):
                    self.run_cycle(directory, [FIRST], lambda head: outcome(head, "validated"),
                                   confirm=lambda _: calls.append("confirm") or True)
            self.assertEqual(calls, [])
            self.assert_not_final(directory)

    def test_receipt_altered_during_execution_prevents_result(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            def execute(head):
                change(directory, "attempt-1-started.json")
                return outcome(head, "validated")
            with self.assertRaises(PermissionError):
                self.run_cycle(directory, [FIRST], execute)
            self.assertTrue((directory / "attempt-1-interrupted.json").is_file())
            self.assertFalse((directory / "attempt-1-result.json").exists())
            self.assert_not_final(directory)

    def test_clean_diagnostic_repair_remains_supervised(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            confirmed = []
            def confirm(request):
                confirmed.append(request["head_sha"])
                return True
            result = self.run_cycle(directory, [FIRST],
                lambda head: outcome(head, "check_failed" if head == FIRST else "validated"),
                confirm=confirm, repair=lambda _: SECOND)
            self.assertEqual(confirmed, [FIRST, SECOND])
            self.assertEqual(result["state"], "candidate_validated")
            self.assertEqual(result["learning_proposal"]["state"], "pending-human-review")
            self.assertFalse(result["integration_allowed"])
            self.assertEqual(cycle.read_report(directory / "repair-result.json")[0]["head_sha"], SECOND)

    def test_clean_paths_preserve_terminal_states_and_pending_lesson(self):
        cases = [
            ([FIRST], "validated", "candidate_validated"),
            ([FIRST], "environment_or_export_blocked", "blocked"),
            ([FIRST], "check_failed", "attempt_budget_exhausted"),
            ([FIRST, SECOND], "check_failed", "candidate_validated"),
        ]
        for heads, state, expected in cases:
            with self.subTest(state=state, heads=heads), tempfile.TemporaryDirectory() as root:
                directory = Path(root)
                result = self.run_cycle(directory, heads, lambda head: outcome(head, state if head == FIRST else "validated"))
                self.assertEqual(result["state"], expected)
                self.assertIs(result["integration_allowed"], False)
                self.assertEqual(cycle.read_report(directory / "result.json")[0], result)
                if len(heads) == 2:
                    lesson = result["learning_proposal"]
                    self.assertEqual(lesson["state"], "pending-human-review")
                    self.assertFalse(lesson["causality_proven"])
                else:
                    self.assertIsNone(result["learning_proposal"])
        with tempfile.TemporaryDirectory() as root:
            result = self.run_cycle(Path(root), [FIRST, SECOND], lambda head: outcome(head, "check_failed"),
                                    confirm=lambda request: request["attempt"] == 1)
            self.assertEqual(result["state"], "operator_cancelled")
            self.assertEqual(len(result["attempts"]), 1)


if __name__ == "__main__":
    unittest.main()
