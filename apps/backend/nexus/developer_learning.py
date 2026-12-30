"""Human-supervised learning from actual local Developer proposal outcomes.

Only the trusted controller constructs observations. No arbitrary report import,
model-written memory, execution, functional correctness claim or automatic ranking.
"""
import argparse
import asyncio
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from uuid import NAMESPACE_URL, uuid5

from nexus import developer_cognition as cognition
from nexus.developer_access import READ_ACTION, managed_operation
from nexus.developer_patch import SHA, digest
from nexus.developer_task_controller import open_managed_controller
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from nexus.learning import DEVELOPER_OBSERVATION_PREFIX as PREFIX, now
from nexus.managed_guardian import managed_identity
from nexus.model_router import ModelCatalog, identity

ACTION = "developer.learning.record"
MAX_OBSERVATIONS = 1000
CONFIDENCE = 0.5  # Review priority only; not a calibrated competence score.
COMMON = {"version", "release_sha", "task", "model_identity", "model_revision",
          "model_profile_sha256", "source_receipt_sha256", "prompt_sha256",
          "model_output_sha256", "outcome", "functional_validation"}


def validate_observation(observation):
    if not isinstance(observation, dict):
        raise ValueError("Invalid Developer observation")
    outcome = observation.get("outcome")
    extra = {"proposal_sha256", "patch_sha256", "output_format"} if outcome == "patch_verified" else set()
    if "target_sha256" in observation:
        extra.add("target_sha256")
    if "rejection_reason" in observation:
        if (outcome!="exact_validation_rejected"
                or not isinstance(observation["rejection_reason"],str)
                or observation["rejection_reason"] not in cognition.RETRY_FEEDBACK):
            raise ValueError("Invalid exact-edit rejection reason")
        extra.add("rejection_reason")
    if "experience_reuse" in observation:
        from nexus.developer_functional_learning import validate_reuse_receipt
        validate_reuse_receipt(observation["experience_reuse"])
        extra.add("experience_reuse")
    if (not isinstance(outcome, str) or outcome not in {"patch_verified", "exact_validation_rejected"}
            or set(observation) != COMMON | extra
            or type(observation["version"]) is not int or observation["version"] != 1
            or observation["task"] != "coding"
            or observation["functional_validation"] is not False
            or type(observation["model_revision"]) is not int or observation["model_revision"] < 1):
        raise ValueError("Invalid Developer observation contract")
    if not isinstance(observation["model_identity"], str):
        raise ValueError("Invalid observation model")
    name, separator, model_digest = observation["model_identity"].rpartition("@")
    if not separator or identity(name, model_digest) != observation["model_identity"]:
        raise ValueError("Invalid observation model")
    release = observation["release_sha"]
    if not isinstance(release, str) or len(release) != 40 or any(c not in "0123456789abcdef" for c in release):
        raise ValueError("Invalid observation release")
    for key in set(observation) - {"version", "release_sha", "task", "model_identity",
                                   "model_revision", "outcome", "functional_validation", "output_format", "experience_reuse", "rejection_reason"}:
        if not isinstance(observation[key], str) or not SHA.fullmatch(observation[key]):
            raise ValueError("Invalid observation digest")
    if outcome == "patch_verified" and (not isinstance(observation["output_format"], str) or observation["output_format"] not in {
            "git-diff-v1", "exact-replacement-v1", "indexed-line-v1", "target-line-v1"}):
        raise ValueError("Invalid observation output format")
    if outcome=="patch_verified" and (("target_sha256" in observation)!=(observation["output_format"]=="target-line-v1")):
        raise ValueError("Targeted observation provenance mismatch")
    if "target_sha256" in observation and "experience_reuse" not in observation:
        raise ValueError("Targeted observation requires approved experience")
    return observation


def observation_row(observation):
    validate_observation(observation)
    evidence_sha = digest(cognition.canonical(observation))
    source = PREFIX + evidence_sha
    key = str(uuid5(NAMESPACE_URL, source))
    # Fixed factual framing; no free-form model text, source lines or goals.
    content = cognition.canonical(observation).decode("ascii")
    return key, source, content, evidence_sha


def verify_stored_observation(key, kind, content, source, confidence):
    if not isinstance(content, str) or len(content) > 4096:
        raise ValueError("Invalid stored observation")
    item = json.loads(content, object_pairs_hook=cognition.unique_object)
    expected, origin, canonical, _ = observation_row(item)
    if (key, kind, content, source, confidence) != (
            expected, "experience", canonical, origin, CONFIDENCE):
        raise ValueError("Stored observation differs from evidence")
    return item


def require_evidence_unchanged(evidence, content):
    """Bind consent and publication to the same canonical evidence bytes."""
    try:
        same = cognition.canonical(evidence) == content.encode("ascii")
    except (TypeError, ValueError, RecursionError):
        same = False
    if not same:
        raise PermissionError("Evidence changed before publication")


def confirm_exact_evidence(title, evidence, content, confirm):
    # A callback receives a detached review document, not the caller's
    # mutable object. Reject both altered review views and caller changes.
    require_evidence_unchanged(evidence, content)
    review = json.loads(content)
    decision = confirm(title, review)
    require_evidence_unchanged(review, content)
    require_evidence_unchanged(evidence, content)
    return decision is True


def _publish(root, guardian, observation, check, confirm):
    key, source, content, evidence_sha = observation_row(observation)
    check()
    guardian.require("learning.write")
    if not confirm_exact_evidence("Registrar observação pendente de revisão; não grava memória",
                                  observation, content, confirm):
        raise PermissionError("Explicit observation confirmation required")
    check()
    require_evidence_unchanged(observation, content)
    epoch = guardian.epoch
    scope = "developer-learning:" + evidence_sha
    token = guardian.approve(ACTION, scope)
    guardian.require(ACTION, scope=scope, approval=token)
    check()
    with guardian.authorized_publication(epoch, (READ_ACTION, "learning.write")):
        with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=rw",
                                     uri=True, timeout=0.75)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            check()
            require_evidence_unchanged(observation, content)
            row = db.execute("SELECT kind,content,source,confidence,state FROM learning_proposals WHERE id=?",
                             (key,)).fetchone()
            if row is None:
                if db.execute("SELECT count(*) FROM learning_proposals WHERE source LIKE ?",
                              (PREFIX+"%",)).fetchone()[0] >= MAX_OBSERVATIONS:
                    raise ValueError("Developer observation capacity reached")
                db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,'pending',?,NULL,NULL)",
                           (key, "experience", content, source, CONFIDENCE, now()))
                state, created = "pending", True
            else:
                if tuple(row[:4]) != ("experience", content, source, CONFIDENCE) or row[4] not in {
                        "pending", "approved", "rejected"}:
                    raise PermissionError("Existing observation differs from verified evidence")
                state, created = row[4], False
            check()
    check()
    return {"id": key, "evidence_sha256": evidence_sha, "state": state,
            "created": created, "memory_written_by_operation": False,
            "authorization_to_execute": False}


async def observe(root, guardian, catalog, *, source, receipt, paths, goal,
                  name, digest, confirm, infer=None, experience_ids=None, indexed=False, target_line=None):
    """Run the production proposal pipeline once and offer a learning observation."""
    request = cognition.scope(source, receipt, paths, goal, name, digest)
    root = Path(root)
    with managed_operation(root, guardian, action=READ_ACTION, approval_action=ACTION) as admission:
        guardian.require("learning.write")
        def check():
            admission()
            with guardian.lock:
                guardian.policy.require("learning.write")
        check()
        release = managed_identity(root).release_sha
        if confirm("Uma inferência local, sem execução ou alteração de código", request) is not True:
            raise PermissionError("Explicit inference confirmation required")
        check()
        try:
            proposal = await cognition.propose(root, guardian, catalog, source=source,
                receipt=receipt, paths=paths, goal=goal, name=name, digest=digest,
                confirmed=True, infer=infer, observe_rejection=True,
                experience_ids=experience_ids,indexed=indexed,target_line=target_line,
                confirm_experience=lambda evidence:confirm("Autorizar contexto de experiência aprovado",evidence))
        except cognition.ProposalRejected as rejection:
            proposal = None
            result = rejection.observation
        else:
            result = {k: proposal[k] for k in ("model_identity", "model_revision",
                "model_profile_sha256", "source_receipt_sha256", "prompt_sha256",
                "model_output_sha256", "proposal_sha256", "patch_sha256", "output_format")}
            result.update(outcome="patch_verified", functional_validation=False)
            if "experience_reuse" in proposal:
                result["experience_reuse"]=proposal["experience_reuse"]
            if "target_sha256" in proposal:
                result["target_sha256"]=proposal["target_sha256"]
        check()
        observation = {"version": 1, "release_sha": release, "task": "coding", **result}
        learning = _publish(root, guardian, observation, check, confirm)
        return {"observation": observation, "learning": learning, "proposal": proposal,
                "authorization_to_execute": False}


def summarize(root, guardian):
    """Counts distinct evidence, not attempts or comparative model ability."""
    root = Path(root)
    with managed_operation(root, guardian, action=READ_ACTION) as check:
        guardian.require("learning.read")
        with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=ro",
                                     uri=True, timeout=0.75)) as db:
            rows = db.execute("SELECT id,kind,content,source,confidence,state FROM learning_proposals "
                              "WHERE source LIKE ? ORDER BY id LIMIT ?",
                              (PREFIX+"%",MAX_OBSERVATIONS+1)).fetchall()
        if len(rows) > MAX_OBSERVATIONS:
            raise ValueError("Developer observation capacity exceeded")
        groups = {}
        for key,kind,content,source,confidence,state in rows:
            check()
            item = verify_stored_observation(key, kind, content, source, confidence)
            if state not in {"pending","approved","rejected"}:
                raise PermissionError("Invalid stored review state")
            group = (item["model_identity"],item["model_profile_sha256"],item["release_sha"])
            counts = groups.setdefault(group,{"model_identity":group[0],"model_profile_sha256":group[1],
                "release_sha":group[2],"patch_verified":0,"exact_validation_rejected":0,
                "pending":0,"approved":0,"rejected":0})
            counts[item["outcome"]] += 1
            counts[state] += 1
        check()
        guardian.policy.require("learning.read")
        return {"groups":[groups[k] for k in sorted(groups)],"distinct_evidence":len(rows),
                "functional_validation":False,"automatic_ranking":False,
                "authorization_to_execute":False}


def confirm(title, evidence):
    print(title)
    print(cognition.canonical(evidence).decode("ascii"))
    return input("Digite YES para confirmar: ") == "YES"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="operation", required=True)
    run = sub.add_parser("observe", allow_abbrev=False)
    for field in ("source", "receipt", "name", "digest", "goal"):
        run.add_argument(field)
    run.add_argument("--paths", nargs="+", required=True)
    run.add_argument("--experience-id", action="append", dest="experience_ids")
    run.add_argument("--indexed-line", action="store_true")
    run.add_argument("--target-line",type=int)
    sub.add_parser("summary", allow_abbrev=False)
    advisory = sub.add_parser("functional-context", allow_abbrev=False)
    advisory.add_argument("name")
    advisory.add_argument("digest")
    advisory.add_argument("--paths", nargs="+", required=True)
    args = parser.parse_args(argv)
    try:
        root, controller = open_managed_controller({ACTION})
        allowed = {READ_ACTION,"learning.read"}
        if args.operation == "observe":
            allowed.update({"learning.write",*cognition.PERMISSIONS})
            if args.experience_ids is not None:
                allowed.add("memory.read")
        elif args.operation == "functional-context":
            allowed.add("memory.read")
        guardian = open_guardian(controller.path.parent,Policy(
            allowed=frozenset(allowed),approval_required=frozenset({ACTION})))
        if args.operation == "summary":
            result = summarize(root,guardian)
        elif args.operation == "functional-context":
            from nexus.developer_functional_learning import approved_context
            result = approved_context(root,guardian,model_identity=identity(args.name,args.digest),
                                      paths=args.paths)
        else:
            catalog = ModelCatalog(root/"nexus.db")
            result = asyncio.run(observe(root,guardian,catalog,source=args.source,
                receipt=args.receipt,paths=args.paths,goal=args.goal,name=args.name,
                digest=args.digest,confirm=confirm,experience_ids=args.experience_ids,indexed=args.indexed_line,target_line=args.target_line))
        print(cognition.canonical(result).decode("ascii"))
        return 0
    except (ValueError,OSError,RuntimeError,EOFError,sqlite3.Error) as error:
        print(cognition.canonical({"state":"operation-unconfirmed",
            "error_type":type(error).__name__,"authorization_to_execute":False}).decode("ascii"),file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
