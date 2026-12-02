"""Interactive maintenance review; records decisions, never authorizes execution."""
import json
import sys

from nexus.selfdev_evidence import inspect_evidence

ACTION = "selfdev.review.record"


def review_interactively(guardian, ledger, proposal_id, *, reviewer,
                         manifest=None, artifacts=None):
    """Trusted maintenance process only. A terminal is not identity authentication."""
    guardian.require(ACTION)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("Interactive maintenance terminal required")
    proposal = ledger.get(proposal_id)
    if proposal["state"] != "pending":
        raise ValueError("Terminal proposal")
    print(json.dumps(proposal, ensure_ascii=True, indent=2))
    decision = input("Record reviewed, rejected, or cancelled (anything else aborts): ")
    if decision not in {"reviewed", "rejected", "cancelled"}:
        return None
    evidence = None
    if decision == "reviewed":
        result = inspect_evidence(guardian, proposal, manifest, artifacts)
        if not result["all_digests_match"] or not result["all_declared_passed"]:
            raise ValueError("Evidence mismatch or declared failure")
        print(json.dumps(result, ensure_ascii=True, indent=2))
        print("Integrity only: independently inspect original results before confirming.")
        evidence = {key: dict(value) for key, value in manifest["checks"].items()}
    notes = input("Review notes: ")
    candidate = proposal["payload"]["candidate_sha"]
    confirmation = f"{decision} {candidate} {proposal['digest']}"
    print("Type the exact decision, candidate and proposal digest:", confirmation)
    if input("Confirmation: ") != confirmation:
        return None
    # Serialize with stop/revocation on this Guardian instance. The controller
    # must remain outside the agent process; no cross-process lock is implied.
    with guardian.lock:
        guardian.require(ACTION)
        return ledger.record_review(
            proposal_id, expected_digest=proposal["digest"], candidate_sha=candidate,
            decision=decision, reviewer=reviewer, notes=notes, evidence=evidence,
        )
