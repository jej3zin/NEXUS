"""One-shot review confirmation and immutable queue binding for the Dot lane."""
from hashlib import sha256
import re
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
    if not isinstance(binding, dict) or set(binding) != BINDING_FIELDS:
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
    for key,minimum in (("agent_revision",0),("model_revision",1),("guardian_epoch",0)):
        if type(binding[key]) is not int or not minimum <= binding[key] <= (1<<53)-1:
            raise ValueError("Invalid revision")


class ReviewBook:
    """Bounded, process-local review snapshots; never a grant or durable authority."""
    def __init__(self):
        self._lock = Lock()
        self._reviews = {}

    def issue(self, guardian, receipt):
        if set(receipt) != RECEIPT_FIELDS or receipt["review_only"] is not True or any(receipt[k] is not False for k in ("authorization_to_execute","queued","inference_executed")):
            raise ValueError("Invalid preview")
        with self._lock:
            now = monotonic()
            self._reviews = {k:v for k,v in self._reviews.items() if v[0] > now}
            if len(self._reviews) >= 64:
                raise ValueError("Too many outstanding reviews")
            review = token_hex(16)
            self._reviews[review] = (now+120,guardian.instance,dict(receipt))
            return dict(receipt,review_id=review)

    def consume(self, guardian, review, *, agent, provider, model, skill, goal):
        if not isinstance(review,str) or not TOKEN.fullmatch(review):
            raise ValueError("Invalid review identity")
        with self._lock:
            entry = self._reviews.pop(review,None)
        if entry is None or entry[0] <= monotonic() or entry[1] != guardian.instance:
            raise PermissionError("Review expired, consumed or from another runtime")
        receipt = entry[2]
        if guardian.epoch != receipt["guardian_epoch"] or guardian.status()["stopped"]:
            raise PermissionError("Review revoked")
        expected = (agent,provider,model,skill,sha256(goal.encode("utf-8")).hexdigest())
        if expected != tuple(receipt[k] for k in ("agent","provider","model","skill","goal_sha256")):
            raise PermissionError("Review intent changed")
        return receipt


reviews = ReviewBook()


def binding_for(guardian, receipt, review_id):
    binding = {k:receipt[k] for k in BINDING_FIELDS - {"review_id","guardian_instance"}}
    binding.update(review_id=review_id,guardian_instance=guardian.instance)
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
