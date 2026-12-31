"""Offline regression of the trusted Local CI report consumer (no executor)."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

CONTROLLER = Path(__file__).resolve().parents[3] / "scripts/local-ci/development-cycle.py"
SPEC = importlib.util.spec_from_file_location("development_report_contract", CONTROLLER)
cycle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cycle)

BASE = "a" * 40
HEAD = "b" * 40
TRUSTED = "d" * 40
HASH = "e" * 64
UNIT = "nexus-validation-" + "1" * 32 + ".service"
CHECKS = [{"name": "backend", "argv": ["pytest"]},
          {"name": "frontend", "argv": ["npm", "test"]}]


def report():
    return {"base_sha": BASE, "head_sha": HEAD, "service_unit": UNIT,
            "executor_sha256": HASH, "integration_allowed": False,
            "state": "checks_completed",
            "preflight": {"ready": True, "graphics": {"ready": True}},
            "results": [{**row, "exit_code": 0} for row in CHECKS],
            "artifact": {"format": "nexus-local-release-v1", "name": HEAD + "-" + "2" * 32,
                         "sha256": HASH, "packaged_health": True},
            "export_error": None}


def failed(**changes):
    return {**report(), "state": "blocked", "artifact": None,
            "results": [{**CHECKS[0], "exit_code": 5}], **changes}


class DevelopmentReportContractTest(unittest.TestCase):
    def classify(self, doc, code=1, verify=None):
        if verify is None:
            verify = lambda _: self.fail("Blocked/inconsistent evidence must not verify an artifact")
        return cycle.classify(doc, base=BASE, head=HEAD, unit=UNIT, executor_sha=HASH,
                              checks=CHECKS, exit_code=code, verify_artifact=verify)

    def test_valid_executor_shapes(self):
        seen = []
        self.assertEqual(self.classify(report(), 0, seen.append)["state"], "validated")
        self.assertEqual(seen, [report()["artifact"]])
        self.assertEqual(self.classify({**report(), "preflight": {"ready": True}}, 0,
                                       seen.append)["state"], "validated")
        self.assertEqual(len(seen), 2)
        cases = {
            "check_failed": failed(),
            "check_failed_legacy_preflight": failed(preflight={"ready": True}),
            "toolchain": failed(preflight={"ready": False}, results=[]),
            "graphics": failed(preflight={"ready": True, "graphics": {"ready": False}}, results=[]),
            "compiler_identity": failed(preflight={"ready": False, "graphics": {"ready": True}}, results=[]),
            "export": failed(results=report()["results"], export_error="PermissionError"),
            "early_no_optional_fields": {
                key: value for key, value in failed(preflight={"ready": False}, results=[]).items()
                if key not in {"artifact", "export_error"}
            },
        }
        for name, doc in cases.items():
            with self.subTest(name=name):
                expected = "check_failed" if name.startswith("check_failed") else "environment_or_export_blocked"
                self.assertEqual(self.classify(doc)["state"], expected)
        # Historical audit replay passes the recorded failed check exit rather
        # than the supervisor's normalized nonzero exit; retain compatibility.
        self.assertEqual(self.classify(failed(), 5)["exit_code"], 5)

    def test_blocked_contradictions_are_not_retryable_or_environment_results(self):
        cases = {
            "artifact_with_failure": failed(artifact=report()["artifact"]),
            "export_with_failure": failed(export_error="RuntimeError"),
            "rows_after_toolchain_denial": failed(preflight={"ready": False}),
            "rows_after_graphics_denial": failed(preflight={"ready": True, "graphics": {"ready": False}}),
            "preflight_missing": failed(preflight=None),
            "preflight_not_bool": failed(preflight={"ready": 1}),
            "graphics_not_bool": failed(preflight={"ready": True, "graphics": {"ready": 1}}),
            "graphics_not_object": failed(preflight={"ready": True, "graphics": None}),
            "ready_without_checks": failed(results=[]),
            "truncated_success_prefix": failed(results=[{**CHECKS[0], "exit_code": 0}]),
            "complete_without_export_error": failed(results=report()["results"]),
            "complete_with_empty_export_error": failed(results=report()["results"], export_error=""),
            "complete_with_nontext_error": failed(results=report()["results"], export_error=True),
            "preflight_denied_with_export_error": failed(preflight={"ready": False}, results=[], export_error="RuntimeError"),
        }
        for name, doc in cases.items():
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.classify(doc)

    def test_success_requires_coherent_preflight_and_exact_artifact(self):
        artifact = {**report()["artifact"], "unrecognized": "field"}
        for changes in (
            {"preflight": {"ready": True, "graphics": {"ready": False}}},
            {"preflight": {"ready": True, "graphics": {"ready": "true"}}},
            {"artifact": artifact},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.classify({**report(), **changes}, 0)

    def test_contradictory_failed_check_never_invokes_repair_or_publishes_result(self):
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            directory.chmod(0o700)
            calls = []
            def execute(head):
                calls.append(head)
                verdict = self.classify(failed(artifact=report()["artifact"]))
                return {**verdict, "head_sha": head, "report_sha256": HASH, "service_unit": UNIT}
            with self.assertRaises(ValueError):
                cycle.run_cycle(directory, BASE, [HEAD], trusted_sha=TRUSTED, manifest_sha=HASH,
                    confirm=lambda _: True, execute=execute, check=lambda: None,
                    repair=lambda _: self.fail("Contradictory evidence invoked repair"))
            self.assertEqual(calls, [HEAD])
            self.assertTrue((directory / "attempt-1-interrupted.json").is_file())
            for name in ("attempt-1-result.json", "repair-result.json", "attempt-2-started.json",
                         "learning-proposal.json", "result.json"):
                self.assertFalse((directory / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
