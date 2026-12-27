"""Opt-in real Ollama acceptance on an artificial, disposable source fixture.

The independent oracle interprets only a fixed, tiny arithmetic grammar.
The default gate never executes model-generated Python. The separately
opted-in cycle executes only exact pre-reviewed synthetic bytes through
the existing guarded offline Developer task sandbox.
"""
import ast
import asyncio
import json
import os
import re
import sys
import tarfile
from pathlib import Path

import pytest

from nexus import developer_cognition as cognition, developer_patch as patch
from nexus import developer_workspace as workspace
from nexus import developer_sandbox as sandbox
from nexus.developer import DeveloperStore
from nexus.developer_import import IMPORT_ACTION, stage_import
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.model_providers import OllamaCatalog
from nexus.model_router import ModelCatalog, identity
from test_developer_access import profile
from test_developer_import import archive
from test_developer_workspace import git

PATH = "apps/backend/nexus/agenda_events.py"
# Synthetic code, not the real agenda module.
BEFORE = b"def combine(a, b):\n    return a - b\n"
AFTER = b"def combine(a, b):\n    return a + b\n"
CASES = ((2, 3), (-2, 5), (0, -4), (9, 0), (-5, -7))
GOAL = ("Fix the arithmetic bug in combine(a, b): it must return the sum "
        "of its two arguments. Preserve the function signature and change "
        "only the incorrect operator.")


TEST_PATH = "test_fixture.py"
TEST_BODY = (
    "import unittest\n"
    "from apps.backend.nexus.agenda_events import combine\n\n"
    "class ArithmeticTests(unittest.TestCase):\n"
    + "".join(
        f"    def test_case_{i}(self):\n"
        f"        self.assertEqual(combine({a}, {b}), {a + b})\n"
        for i, (a, b) in enumerate(CASES)
    )
).encode("ascii")


def verify_native_receipt(result, row, name, head, *, passed):
    """Independent strict check of exact-commit results from the fixed suite."""
    state, code = ("passed", 0) if passed else ("failed", 1)
    assert result["state"] == row["state"] == state
    assert result["exit_code"] == row["exit_code"] == code
    assert result["commit_sha"] == row["commit_sha"] == head
    assert row["workspace"] == name and result["run_id"] == row["id"]
    log = result["log"]
    assert log == row["log"] and patch.digest(log.encode()) == row["log_sha256"]
    manifest = cognition.canonical({
        "version": 1, "task": "python-tests",
        "argv": ["/usr/bin/python", "-m", "unittest", "discover"],
        "network": "disabled", "workspace": "read-only", "timeout_seconds": 60,
    })
    assert cognition.canonical(json.loads(row["manifest"])) == manifest
    assert re.findall(r"(?m)^Ran ([0-9]+) tests? in [0-9.]+s$", log) == ["5"]
    lines = log.strip().splitlines()
    assert lines[-1] == ("OK" if passed else "FAILED (failures=4)")
    assert "skipped=" not in log
    if not passed:
        assert len(re.findall(r"(?m)^FAIL: test_case_[0-9]+ ", log)) == 4
    return row["log_sha256"]


def test_native_cycle_receipt_rejects_inconsistent_evidence():
    head = "a" * 40
    log = ".....\nRan 5 tests in 0.001s\n\nOK\n"
    result = {"run_id": "fixture", "commit_sha": head, "state": "passed",
              "exit_code": 0, "log": log}
    row = {**result, "id": "fixture", "workspace": "review",
           "log_sha256": patch.digest(log.encode()),
           "manifest": cognition.canonical({
               "version": 1, "task": "python-tests",
               "argv": ["/usr/bin/python", "-m", "unittest", "discover"],
               "network": "disabled", "workspace": "read-only",
               "timeout_seconds": 60,
           }).decode()}
    assert verify_native_receipt(result, row, "review", head, passed=True) == row["log_sha256"]
    for changed in (
        {"log_sha256": "b" * 64}, {"commit_sha": "c" * 40},
        {"workspace": "base"}, {"exit_code": 1}, {"manifest": "{}"},
    ):
        with pytest.raises(AssertionError):
            verify_native_receipt(result, {**row, **changed}, "review", head, passed=True)
    for bad in (log.replace("5 tests", "0 tests"), log.replace("OK", "OK (skipped=1)")):
        with pytest.raises(AssertionError):
            verify_native_receipt({**result, "log": bad},
                                  {**row, "log": bad, "log_sha256": patch.digest(bad.encode())},
                                  "review", head, passed=True)


async def propose_cycle_once(propose, goal, confirm, report):
    """At most one fresh, supervised retry for exact empty edits only."""
    try:
        return await propose(goal)
    except cognition.ProposalRejected as rejected:
        evidence = rejected.observation
        if evidence.get("rejection_reason") != "no_edits":
            raise
        report(evidence)
        retry = cognition.retry_goal(goal, "no_edits")
        scope = patch.digest(cognition.canonical({
            "rejected_observation": evidence, "goal": retry,
        }))
        if confirm("one-local-no-edits-retry:" + scope) is not True:
            raise PermissionError("Operator declined bounded retry") from rejected
        candidate = await propose(retry)
        for key in ("model_identity", "model_revision", "model_profile_sha256",
                    "source_receipt_sha256"):
            if candidate[key] != evidence[key]:
                raise PermissionError("Retry identity changed")
        return candidate


@pytest.mark.parametrize("mode,calls", [
    ("recover", 2), ("decline", 1), ("repeat_empty", 2),
    ("nonempty_rejection", 1), ("changed_identity", 2), ("revoked", 2),
])
def test_cycle_retry_never_loops_or_retries_other_errors(mode, calls):
    identity = {"model_identity": "fixture", "model_revision": 1,
                "model_profile_sha256": "a"*64, "source_receipt_sha256": "b"*64}
    invocations, approvals, observed = [], [], []
    evidence = {**identity, "rejection_reason": (
        "invalid_line_replacement" if mode == "nonempty_rejection" else "no_edits")}
    async def propose(goal):
        invocations.append(goal)
        if len(invocations) == 1 or mode == "repeat_empty":
            raise cognition.ProposalRejected(evidence)
        if mode == "revoked":
            raise PermissionError("Guardian fixture revoked")
        return {**identity, **({"model_revision": 2} if mode == "changed_identity" else {})}
    def confirm(scope):
        approvals.append(scope)
        return mode != "decline"
    run = lambda: asyncio.run(propose_cycle_once(propose, GOAL, confirm, observed.append))
    if mode == "recover":
        assert run() == identity
    else:
        error = PermissionError if mode in {"decline", "changed_identity", "revoked"} else cognition.ProposalRejected
        with pytest.raises(error):
            run()
    assert len(invocations) == calls
    assert len(approvals) == len(observed) == (0 if mode == "nonempty_rejection" else 1)
    if calls == 2:
        assert invocations[1] == cognition.retry_goal(GOAL, "no_edits")


def score(source):
    """Trusted independent evaluator of this exact fixture grammar."""
    if source not in (BEFORE, AFTER):
        raise ValueError("Candidate differs from the reviewed fixture grammar")
    tree = ast.parse(source)
    expression = tree.body[0].body[0].value
    if not isinstance(expression, ast.BinOp):
        raise ValueError("Expected fixed arithmetic expression")
    if isinstance(expression.op, ast.Add):
        operation = lambda a, b: a + b
    elif isinstance(expression.op, ast.Sub):
        operation = lambda a, b: a - b
    else:
        raise ValueError("Unexpected arithmetic operator")
    return sum(operation(a, b) == a + b for a, b in CASES)


def verify_candidate(proposal, receipt):
    raw = proposal["patch"].encode("utf-8")
    if (proposal["state"] != "proposal"
            or proposal["source_receipt_sha256"] != receipt
            or proposal["authorization_to_execute"] is not False
            or proposal["source_written"] is not False
            or proposal["tests_executed"] is not False
            or patch.digest(raw) != proposal["patch_sha256"]):
        raise ValueError("Invalid inert proposal evidence")
    evidence = {k: v for k, v in proposal.items() if k not in {"patch", "proposal_sha256"}}
    if patch.digest(cognition.canonical(evidence)) != proposal["proposal_sha256"]:
        raise ValueError("Proposal evidence digest mismatch")
    changes = patch.apply_exact(raw, {PATH: BEFORE}, lambda: None)
    if changes != {PATH: AFTER}:
        raise ValueError("Model did not produce the exact expected correction")
    if proposal["changes"] != [{"path": PATH, "before_sha256": patch.digest(BEFORE),
                                "after_sha256": patch.digest(AFTER)}]:
        raise ValueError("Unexpected change evidence")
    if score(BEFORE) >= len(CASES) or score(AFTER) != len(CASES):
        raise ValueError("Independent oracle failed")
    return raw


def test_independent_oracle_detects_bug_and_rejects_arbitrary_code():
    assert score(BEFORE) == 1
    assert score(AFTER) == len(CASES)
    for source in (b"import os\n", AFTER + b"print(1)\n",
                   AFTER.replace(b"a + b", b"a * b")):
        with pytest.raises(ValueError):
            score(source)


def test_oracle_rejects_tampered_proposal():
    raw = (f"diff --git a/{PATH} b/{PATH}\n--- a/{PATH}\n+++ b/{PATH}\n"
           "@@ -1,2 +1,2 @@\n def combine(a, b):\n-    return a - b\n"
           "+    return a + b\n").encode()
    receipt = "a" * 64
    evidence = {"state": "proposal", "source_receipt_sha256": receipt,
                "authorization_to_execute": False, "source_written": False,
                "tests_executed": False, "patch_sha256": patch.digest(raw),
                "changes": [{"path": PATH, "before_sha256": patch.digest(BEFORE),
                             "after_sha256": patch.digest(AFTER)}]}
    proposal = {**evidence, "patch": raw.decode(),
                "proposal_sha256": patch.digest(cognition.canonical(evidence))}
    assert verify_candidate(proposal, receipt) == raw
    for change in ({"patch": raw.decode() + "\n"}, {"tests_executed": True},
                   {"proposal_sha256": "b" * 64}, {"source_receipt_sha256": "c" * 64}):
        with pytest.raises(ValueError):
            verify_candidate({**proposal, **change}, receipt)


def confirm(scope):
    print("Escopo descartavel:", scope, flush=True)
    return input("Digite YES para autorizar esta etapa: ") == "YES"


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_LIVE_COGNITION") != "1",
                    reason="Opt-in real local Ollama acceptance only")
def test_live_ollama_cognitive_candidate(profile, tmp_path):
    if os.getuid() == 0 or not sys.stdin.isatty():
        pytest.fail("Normal-user interactive terminal required; use pytest -s")
    name = os.environ.get("NEXUS_LIVE_MODEL", "")
    digest = os.environ.get("NEXUS_LIVE_DIGEST", "")
    ident = identity(name, digest)
    if not re.fullmatch(r"[0-9a-f]{64}", digest) or name.casefold().endswith((":cloud", "-cloud")):
        pytest.fail("Explicit reviewed local model name and full digest required")
    root, _, owner, _ = profile
    catalog = ModelCatalog(root / "nexus.db")
    with_learning = os.environ.get("NEXUS_TEST_LIVE_LEARNING") == "1"
    with_cycle = os.environ.get("NEXUS_TEST_LIVE_CYCLE") == "1"
    if with_cycle and with_learning:
        pytest.fail("Select either functional cycle or learning qualification")
    from nexus import developer_learning as learning
    from nexus.learning import LearningStore
    from contextlib import closing
    import sqlite3
    permissions = {"developer.read", "models.configure", *cognition.PERMISSIONS}
    if with_learning:
        permissions.update({"learning.read", "learning.write"})
    cognitive = open_guardian(owner.path.parent, Policy(
        allowed=frozenset(permissions),
        approval_required=frozenset({learning.ACTION}) if with_learning else frozenset()))
    actions = {IMPORT_ACTION, patch.ACTION, workspace.ACTION, workspace.REVIEW_ACTION}
    if with_cycle:
        actions.add(sandbox.ACTION)
    controller = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}), approval_required=frozenset(actions)))
    installed = asyncio.run(OllamaCatalog().installed())
    rows = [row for row in installed if identity(row["name"], row["digest"]) == ident]
    assert len(rows) == 1, "Exact local model not installed; no download attempted"
    size = rows[0]["size_bytes"]
    # Conservative host RAM estimate for the disposable reviewed profile.
    ram_mib = max(512, (size + 1048575) // 1048576 + 1024)
    print("LIVE COGNITION MODEL:", ident, flush=True)
    print("Estimated RAM admission MiB:", ram_mib, flush=True)
    print("Only synthetic arithmetic source will be sent to loopback Ollama.", flush=True)
    if not confirm("local-inference-and-fixture:" + ident):
        pytest.fail("Operator declined")
    catalog.save(cognitive, {
        "name": name, "digest": digest, "tasks": ["coding"],
        "context_tokens": 4096, "quantization": rows[0]["quantization_reported"],
        "device": "cpu", "ram_mib": ram_mib, "vram_mib": 0,
        "quality": 3, "latency": 3,
    }, installed, 0, True)
    source = tmp_path / "live-source.tar"
    entries = [(PATH, tarfile.REGTYPE, BEFORE)]
    if with_cycle:
        entries.append((TEST_PATH, tarfile.REGTYPE, TEST_BODY))
    source_sha = archive(source, entries)
    # Only fixed synthetic setup data; no model-created inputs yet.
    stage_import(root, controller, "original", source, source_sha, confirm=confirm)
    receipt = patch.digest((root / "source-imports/original/receipt.json").read_bytes())
    base = workspace.promote_draft(root, controller, "original", "base", receipt, confirm=confirm)
    print("BASE ORACLE:", score(BEFORE), "/", len(CASES), flush=True)
    baseline = None
    goal = GOAL
    if with_cycle:
        base_work = root / "workspaces/base"
        assert git(base_work, "show", base["commit_sha"] + ":" + PATH) == BEFORE
        assert git(base_work, "show", base["commit_sha"] + ":" + TEST_PATH) == TEST_BODY
        baseline = sandbox.run_task(root, controller, "base", "python-tests",
                                    base["commit_sha"], confirm=confirm)
        baseline_sha = verify_native_receipt(
            baseline, DeveloperStore(root / "nexus.db").run_detail(baseline["run_id"]),
            "base", base["commit_sha"], passed=False)
        print("LIVE BASELINE TEST RECEIPT", cognition.canonical({
            "run_id": baseline["run_id"], "commit_sha": base["commit_sha"],
            "log_sha256": baseline_sha, "exit_code": 1, "passed": 1, "tests": 5,
        }).decode(), flush=True)
        goal += " The isolated baseline test run failed four of five assertions."
    observed = {}
    async def observe_real_inference(*args, **kwargs):
        # This is the production router, not a mock or a replacement answer.
        result = await cognition.generate_local(*args, **kwargs)
        text = result.get("text")
        if isinstance(text, str):
            raw = text.encode("utf-8")
            observed["sha256"] = patch.digest(raw)
            print("LIVE MODEL RESPONSE", cognition.canonical({
                "bytes": len(raw), "sha256": patch.digest(raw),
                "ends_lf": raw.endswith(b"\n"),
                "starts_diff": raw.startswith(b"diff --git "),
                "starts_json": raw.lstrip().startswith(b"{"),
                "contains_cr": b"\r" in raw,
                "contains_fence": b"```" in raw,
                "has_control": any(ord(c) < 32 and c not in "\n\t" or ord(c) == 127 for c in text),
                "elapsed_ms": result.get("elapsed_ms"),
            }).decode(), flush=True)
            # This fixture contains only public synthetic arithmetic; expose
            # bounded escaped text for diagnosis, never in production logs.
            if len(raw) <= 2048:
                print("LIVE SYNTHETIC RESPONSE", cognition.canonical({"text": text}).decode(), flush=True)
        return result
    if with_learning:
        def learning_confirm(title, evidence):
            print(title, cognition.canonical(evidence).decode("ascii"), flush=True)
            return input("Digite YES para confirmar: ") == "YES"
        learned = asyncio.run(learning.observe(root, cognitive, catalog,
            source="original", receipt=receipt, paths=[PATH], goal=goal,
            name=name, digest=digest, confirm=learning_confirm, infer=observe_real_inference))
        proposal = learned["proposal"]
        key = learned["learning"]["id"]
        item = LearningStore(root/"nexus.db").get(key)
        assert item["state"] == "pending"
        with closing(sqlite3.connect(root/"nexus.db")) as db:
            assert db.execute("SELECT count(*) FROM memories WHERE id=?", (key,)).fetchone()[0] == 0
        summary = learning.summarize(root,cognitive)
        assert summary["distinct_evidence"] == 1
        print("LIVE LEARNING PENDING", cognition.canonical(learned["learning"]).decode(), flush=True)
        assert proposal is not None, "Model output rejected; only pending rejection observation retained"
    else:
        async def propose_goal(attempt_goal):
            return await cognition.propose(root, cognitive, catalog,
                source="original", receipt=receipt, paths=[PATH], goal=attempt_goal,
                name=name, digest=digest, confirmed=True, infer=observe_real_inference,
                observe_rejection=with_cycle)
        if with_cycle:
            proposal = asyncio.run(propose_cycle_once(propose_goal, goal, confirm,
                lambda evidence: print("LIVE REJECTED PROPOSAL",
                    cognition.canonical(evidence).decode(), flush=True)))
        else:
            proposal = asyncio.run(propose_goal(goal))
    assert proposal["model_identity"] == ident and proposal["provider"] == "ollama"
    raw = verify_candidate(proposal, receipt)
    assert observed["sha256"] == proposal["model_output_sha256"]
    if proposal["output_format"] == "git-diff-v1":
        original = raw[:-1] if proposal["final_lf_appended"] else raw
        assert patch.digest(original) == proposal["model_output_sha256"]
    else:
        assert proposal["output_format"] == "exact-replacement-v1"
        assert proposal["final_lf_appended"] is False
    print("LIVE PROPOSAL SHA256:", proposal["proposal_sha256"], flush=True)
    # JSON escaping prevents terminal escape sequences from model text.
    print(cognition.canonical({"patch": proposal["patch"],
                               "sha256": proposal["patch_sha256"]}).decode(), flush=True)
    patch.stage_patch(root, controller, "original", "candidate", raw,
                      receipt, proposal["patch_sha256"], confirm=confirm)
    target_receipt = patch.digest((root / "source-imports/candidate/receipt.json").read_bytes())
    review = workspace.prepare_review(root, controller, "base", "candidate",
        "review", "review-live", base["commit_sha"], target_receipt, confirm=confirm)
    work = root / "workspaces/review"
    head = review["commit_sha"]
    assert git(work, "rev-list", "--parents", "-n", "1", head).split() == [
        head.encode(), base["commit_sha"].encode()]
    assert git(work, "show", base["commit_sha"] + ":" + PATH) == BEFORE
    candidate = git(work, "show", head + ":" + PATH)
    assert candidate == AFTER
    assert git(work, "remote") == b""
    assert (root / "source-imports/original/source" / PATH).read_bytes() == BEFORE
    assert git(root / "workspaces/base", "rev-parse", "HEAD").decode().strip() == base["commit_sha"]
    assert not controller.approvals
    assert score(candidate) == len(CASES)
    if with_learning:
        assert learned["observation"]["outcome"] == "patch_verified"
        assert learned["observation"]["functional_validation"] is False
        # Explicit human review of the bounded observation, not automatic
        # learning of arbitrary generated code or promotion of the candidate.
        if not learning_confirm("Aprovar observação de patch verificado na memória descartável",
                                learned["observation"]):
            pytest.fail("Operator declined memory review")
        controller.require("developer.execute")
        cognitive.require("learning.read")
        # A disposable reviewer with the same permissions as the existing
        # Learning API; never grant memory.write to the inference controller.
        reviewer = open_guardian(owner.path.parent,Policy(
            allowed=frozenset({"learning.review","memory.write"})))
        reviewer.require("learning.review")
        reviewer.require("memory.write")
        store=LearningStore(root/"nexus.db")
        assert store.review(key,"approved","Operator reviewed exact patch observation")["state"]=="approved"
        with closing(sqlite3.connect(root/"nexus.db")) as db:
            memory=db.execute("SELECT content,source FROM memories WHERE id=?", (key,)).fetchone()
            assert memory == (item["content"],"learning:"+key)
        assert learning.summarize(root,cognitive)["groups"][0]["approved"] == 1
        print("LIVE LEARNING REVIEW PASS", cognition.canonical({
            "learning_id":key,"evidence_sha256":learned["learning"]["evidence_sha256"],
            "pending_before_review":True,"memory_after_review":True,
            "functional_validation_in_memory":False,
            "disposable_profile":True,"authorization_to_execute":False}).decode(), flush=True)
    if with_cycle:
        # Only the exact known-safe candidate and immutable trusted tests enter
        # the existing fixed, human-authorized sandbox; no arbitrary model code.
        assert git(work, "show", head + ":" + TEST_PATH) == TEST_BODY
        assert git(work, "diff", "--name-only", base["commit_sha"], head).splitlines() == [PATH.encode()]
        checked = sandbox.run_task(root, controller, "review", "python-tests",
                                   head, confirm=confirm)
        store = DeveloperStore(root / "nexus.db")
        checked_sha = verify_native_receipt(
            checked, store.run_detail(checked["run_id"]), "review", head, passed=True)
        assert baseline["run_id"] != checked["run_id"]
        assert len(store.runs()) == 2
        assert verify_native_receipt(baseline, store.run_detail(baseline["run_id"]),
                                     "base", base["commit_sha"], passed=False) == baseline_sha
        assert git(root / "workspaces/base", "rev-parse", "HEAD").decode().strip() == base["commit_sha"]
        assert git(work, "rev-parse", "HEAD").decode().strip() == head
        assert git(work, "remote") == b""
        assert not controller.approvals
        print("LIVE FUNCTIONAL CYCLE PASS", cognition.canonical({
            "baseline_run": baseline["run_id"], "baseline_log_sha256": baseline_sha,
            "candidate_run": checked["run_id"], "candidate_log_sha256": checked_sha,
            "base_sha": base["commit_sha"], "head_sha": head,
            "tests_sha256": patch.digest(TEST_BODY), "baseline_passed": 1,
            "candidate_passed": 5, "cases": 5, "integration_allowed": False,
            "disposable_profile": True, "review_required": True,
        }).decode(), flush=True)
    print("CANDIDATE ORACLE:", score(candidate), "/", len(CASES), flush=True)
    print("LIVE COGNITIVE FIXTURE PASS", cognition.canonical({
        "model_identity": ident, "proposal_sha256": proposal["proposal_sha256"],
        "patch_sha256": proposal["patch_sha256"], "base_sha": base["commit_sha"],
        "model_output_sha256": proposal["model_output_sha256"],
        "final_lf_appended": proposal["final_lf_appended"],
        "output_format": proposal["output_format"],
        "head_sha": head, "baseline_passed": score(BEFORE),
        "candidate_passed": score(candidate), "cases": len(CASES),
        "generated_code_executed": with_cycle, "integration_allowed": False,
    }).decode(), flush=True)
