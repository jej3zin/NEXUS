"""One-shot review confirmation and immutable queue binding for the Dot lane."""
from hashlib import sha256
import re
from contextlib import closing
import sqlite3
from secrets import token_hex
from threading import Lock
from time import monotonic

from nexus.model_router import identity

RECEIPT_FIELDS = frozenset({"agent","provider","model","skill","goal_sha256","agent_revision",
                            "model_revision","guardian_epoch","review_only","authorization_to_execute",
                            "queued","inference_executed"})
BINDING_FIELDS = (RECEIPT_FIELDS - {"review_only","authorization_to_execute","queued","inference_executed"}) | {
    "review_id","guardian_instance"}
TOKEN = re.compile(r"[0-9a-f]{32}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def validate_binding(binding):
    if not isinstance(binding, dict) or set(binding) not in (BINDING_FIELDS, BINDING_FIELDS | {"permission_id"}, BINDING_FIELDS | {"project_ref"}):
        raise ValueError("Invalid Dot binding")
    if binding["agent"] not in ("planner","archivist","reviewer") or binding["provider"] != "ollama":
        raise ValueError("Unsupported Dot runtime")
    model = binding["model"]
    if not isinstance(model, str) or model.count("@") != 1 or identity(*model.split("@")) != model or model.split("@")[0].casefold().endswith((":cloud","-cloud")):
        raise ValueError("Invalid Dot model")
    skill = binding["skill"]
    if skill is not None and (not isinstance(skill,str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}@(100|[1-9][0-9]?)",skill)):
        raise ValueError("Invalid Dot skill")
    for key in ("review_id","guardian_instance"):
        if not isinstance(binding[key], str) or not TOKEN.fullmatch(binding[key]):
            raise ValueError("Invalid review identity")
    if not isinstance(binding["goal_sha256"], str) or not DIGEST.fullmatch(binding["goal_sha256"]):
        raise ValueError("Invalid goal digest")
    if "permission_id" in binding and (skill is not None or not isinstance(binding["permission_id"], str) or not TOKEN.fullmatch(binding["permission_id"])):
        raise ValueError("Invalid standing permission binding")
    if "project_ref" in binding:
        from nexus.project_dot import validate_reference
        validate_reference(binding["project_ref"])
        if skill is not None:
            raise ValueError("Project Dot does not authorize skills")
    for key,minimum in (("agent_revision",0),("model_revision",1),("guardian_epoch",0)):
        if type(binding[key]) is not int or not minimum <= binding[key] <= (1<<53)-1:
            raise ValueError("Invalid revision")


class ReviewBook:
    """Bounded, process-local review snapshots; never a grant or durable authority."""
    def __init__(self):
        self._lock = Lock()
        self._reviews = {}

    def issue(self, guardian, receipt, *, project_ref=None):
        if set(receipt) != RECEIPT_FIELDS or receipt["review_only"] is not True or any(receipt[k] is not False for k in ("authorization_to_execute","queued","inference_executed")):
            raise ValueError("Invalid preview")
        if project_ref is not None:
            from nexus.project_dot import validate_reference
            validate_reference(project_ref)
        with self._lock:
            now = monotonic()
            self._reviews = {k:v for k,v in self._reviews.items() if v[0] > now}
            if len(self._reviews) >= 64:
                raise ValueError("Too many outstanding reviews")
            review = token_hex(16)
            self._reviews[review] = (now+120,guardian.instance,dict(receipt),dict(project_ref) if project_ref is not None else None)
            return dict(receipt,review_id=review)

    def consume(self, guardian, review, *, agent, provider, model, skill, goal, project_ref=None):
        if not isinstance(review,str) or not TOKEN.fullmatch(review):
            raise ValueError("Invalid review identity")
        with self._lock:
            entry = self._reviews.pop(review,None)
        if entry is None or entry[0] <= monotonic() or entry[1] != guardian.instance:
            raise PermissionError("Review expired, consumed or from another runtime")
        receipt = entry[2]
        if entry[3] != project_ref:
            raise PermissionError("Project review changed")
        if guardian.status()["stopped"] or guardian.epoch != receipt["guardian_epoch"]:
            raise PermissionError("Review revoked")
        expected = (agent,provider,model,skill,sha256(goal.encode("utf-8")).hexdigest())
        if expected != tuple(receipt[k] for k in ("agent","provider","model","skill","goal_sha256")):
            raise PermissionError("Review intent changed")
        return receipt


reviews = ReviewBook()


def binding_for(guardian, receipt, review_id, permission_id=None, *, project_ref=None):
    binding = {k:receipt[k] for k in BINDING_FIELDS - {"review_id","guardian_instance"}}
    binding.update(review_id=review_id,guardian_instance=guardian.instance)
    if permission_id is not None:
        binding["permission_id"] = permission_id
    if project_ref is not None:
        binding["project_ref"] = dict(project_ref)
    validate_binding(binding)
    return binding


def check_binding(guardian, store, task, item, binding, catalog, skills, *, check_model=True):
    """Revalidate exact intent and runtime. Called at admission and effect boundaries."""
    validate_binding(binding)
    if (guardian.instance != binding["guardian_instance"] or guardian.epoch != binding["guardian_epoch"]
            or guardian.status()["stopped"] or store.dot_binding(task) != binding
            or item["agent"] != binding["agent"] or sha256(item["goal"].encode()).hexdigest() != binding["goal_sha256"]
            or store.controls.ticket(item["agent"]) != binding["agent_revision"]):
        raise PermissionError("Dot binding changed or revoked")
    if "project_ref" in binding:
        from nexus.project_dot import require_intent
        from nexus.guardian import Decision
        if guardian.policy.evaluate("projects.read") != Decision.ALLOW:
            raise PermissionError("Project read denied")
        with closing(store.connect()) as db:
            db.execute("BEGIN")
            require_intent(db, binding["project_ref"], item["agent"], item["goal"])
        if guardian.status()["stopped"] or guardian.epoch != binding["guardian_epoch"]:
            raise PermissionError("Project Dot revoked")
    if "permission_id" in binding:
        require_permission(guardian, binding["permission_id"], binding, store=store)
    if not check_model:
        return
    rows = [row for row in catalog.list(guardian) if row["identity"] == binding["model"]]
    if len(rows) != 1 or rows[0]["revision"] != binding["model_revision"]:
        raise PermissionError("Dot model profile changed")
    if binding["skill"] is not None:
        slug, version = binding["skill"].split("@")
        if skills is None or not any(row["slug"] == slug and row["version"] == int(version)
                                     for row in skills.discover(guardian)):
            raise PermissionError("Dot skill revoked")


# Standing consent is only a convenience for repeating an exact text-only
# request. It is not a Guardian approval token or a permission-policy change.
SCOPE_FIELDS = BINDING_FIELDS - {"review_id","guardian_instance"}
PERMISSION_ACTIONS = ("agents.read","agents.write","agents.run","models.read","resources.read","chat.generate")


def _scope(binding):
    return {k: binding[k] for k in SCOPE_FIELDS}


def _audit_permission(guardian, action, decision):
    # No prompt text, digest or token in the Guardian audit.
    with closing(sqlite3.connect(guardian.path.resolve().as_uri()+"?mode=rw",uri=True)) as db, db:
        guardian._audit(db, action, decision)


def _prune(guardian):
    epoch = guardian.epoch
    guardian.dot_permissions = {k:v for k,v in guardian.dot_permissions.items()
                                if v["guardian_epoch"] == epoch and not guardian.status()["stopped"]}


def issue_permission(guardian, binding):
    validate_binding(binding)
    if "project_ref" in binding or binding["skill"] is not None or binding["guardian_instance"] != guardian.instance:
        raise PermissionError("Standing permission is text-only and runtime-bound")
    with guardian.lock:
        _prune(guardian)
        if guardian.status()["stopped"] or guardian.epoch != binding["guardian_epoch"]:
            raise PermissionError("Standing permission revoked")
        for action in PERMISSION_ACTIONS:
            guardian.require(action)
        scope = _scope(binding)
        if any(row == scope for row in guardian.dot_permissions.values()):
            raise ValueError("Standing permission already exists")
        if len(guardian.dot_permissions) >= 64:
            raise ValueError("Standing permission capacity")
        key = token_hex(16)
        _audit_permission(guardian,"dot.permission.create","allow")
        guardian.dot_permissions[key] = scope
        return key


def require_permission(guardian, key, binding, *, store=None):
    if "project_ref" in binding:
        raise PermissionError("Project Dot requires one-task consent")
    with guardian.lock:
        _prune(guardian)
        if guardian.status()["stopped"] or binding["guardian_instance"] != guardian.instance:
            raise PermissionError("Standing permission revoked")
        if key in guardian.dot_permissions:
            if guardian.dot_permissions[key] != _scope(binding):
                raise PermissionError("Standing permission changed")
            return
        from nexus.dot_permissions_persistent import require
        require(guardian,store,key,binding)


def list_permissions(guardian, *, store=None):
    with guardian.lock:
        guardian.require("guardian.read")
        _prune(guardian)
        from nexus.dot_permissions_persistent import list_rules
        return ([{"id":key,**value} for key,value in guardian.dot_permissions.items()]
                + list_rules(guardian,store))


def revoke_permission(guardian, key, *, store=None):
    with guardian.lock:
        guardian.require("guardian.read")
        _prune(guardian)
        if key in guardian.dot_permissions:
            # Revocation is fail closed even if the audit write fails.
            del guardian.dot_permissions[key]
            _audit_permission(guardian,"dot.permission.revoke","allow")
            return True
        from nexus.dot_permissions_persistent import revoke
        return revoke(guardian,store,key)
