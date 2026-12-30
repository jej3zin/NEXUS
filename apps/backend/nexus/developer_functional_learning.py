"""Bounded functional evidence, separate from textual proposal observations.

Trusted Local CI controller only. No public import API, model-written memory,
causal assertion, ranking, or authority to execute.
"""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from uuid import UUID, NAMESPACE_URL, uuid5

from nexus import developer_cognition as cognition
from nexus import developer_learning as textual
from nexus.developer_access import READ_ACTION, managed_operation
from nexus.developer_patch import digest, SHA
from nexus.learning import DEVELOPER_FUNCTIONAL_PREFIX as PREFIX, now
from nexus.memory import active_clause

ACTION = "developer.learning.functional"
MAX_RECORDS = 1000
CONFIDENCE = 0.5
GIT_SHA = re.compile(r"[0-9a-f]{40}")
UNIT = re.compile(r"nexus-validation-[0-9a-f]{32}\.service")
FIELDS = {"version","task","outcome","functional_validation","causality_proven",
          "integration_allowed","network_allowed","trusted_sha","base_sha",
          "head_sha","controller_sha256","failed_report_sha256","validated_report_sha256",
          "failed_unit","validated_unit","failed_check","artifact_sha256",
          "proposal_sha256","patch_sha256","source_receipt_sha256","observation_id",
          "model_identity","model_profile_sha256","paths"}


def row_for(evidence):
    if (not isinstance(evidence,dict) or set(evidence)!=FIELDS
            or type(evidence["version"]) is not int or evidence["version"]!=1
            or evidence["task"]!="coding"
            or evidence["outcome"]!="later_candidate_validated"
            or evidence["functional_validation"] is not True
            or evidence["causality_proven"] is not False
            or evidence["integration_allowed"] is not False
            or evidence["network_allowed"] is not False
            or evidence["failed_check"]!="frontend"):
        raise ValueError("Invalid functional evidence contract")
    for key in ("trusted_sha","base_sha","head_sha"):
        if not isinstance(evidence[key],str) or not GIT_SHA.fullmatch(evidence[key]):
            raise ValueError("Invalid functional Git identity")
    if len({evidence[k] for k in ("trusted_sha","base_sha","head_sha")})!=3:
        raise ValueError("Distinct functional commits required")
    for key in (k for k in FIELDS if k.endswith("_sha256")):
        if not isinstance(evidence[key],str) or not SHA.fullmatch(evidence[key]):
            raise ValueError("Invalid functional digest")
    if evidence["failed_report_sha256"]==evidence["validated_report_sha256"]:
        raise ValueError("Distinct validation reports required")
    for key in ("failed_unit","validated_unit"):
        if not isinstance(evidence[key],str) or not UNIT.fullmatch(evidence[key]):
            raise ValueError("Invalid validation service identity")
    if evidence["failed_unit"]==evidence["validated_unit"]:
        raise ValueError("Distinct validation services required")
    key=evidence["observation_id"]
    if not isinstance(key,str) or str(UUID(key))!=key:
        raise ValueError("Invalid observation identity")
    ident=evidence["model_identity"]
    if not isinstance(ident,str):
        raise ValueError("Invalid model identity")
    name,sep,revision=ident.rpartition("@")
    if not sep or cognition.identity(name,revision)!=ident:
        raise ValueError("Invalid model identity")
    paths=evidence["paths"]
    if (not isinstance(paths,list) or not 1<=len(paths)<=2
            or any(not isinstance(p,str) or p not in cognition.ALLOWED_PATHS for p in paths)
            or paths!=sorted(set(paths))):
        raise ValueError("Invalid functional source scope")
    raw=cognition.canonical(evidence)
    sha=digest(raw)
    source=PREFIX+sha
    return str(uuid5(NAMESPACE_URL,source)),source,raw.decode("ascii"),sha


def linked_observation(db,evidence):
    row=db.execute("SELECT id,kind,content,source,confidence,state FROM learning_proposals WHERE id=?",
                   (evidence["observation_id"],)).fetchone()
    if row is None or row[5] not in {"pending","approved","rejected"}:
        raise ValueError("Missing linked textual observation")
    observed=textual.verify_stored_observation(*row[:5])
    if observed["outcome"]!="patch_verified" or any(observed[k]!=evidence[k] for k in (
            "model_identity","model_profile_sha256","source_receipt_sha256",
            "proposal_sha256","patch_sha256")):
        raise ValueError("Functional observation linkage mismatch")
    return observed


def verify_stored_functional(key,kind,content,source,confidence,db):
    if not isinstance(content,str) or len(content)>4096:
        raise ValueError("Invalid stored functional evidence")
    evidence=json.loads(content,object_pairs_hook=cognition.unique_object)
    expected,origin,canonical,_=row_for(evidence)
    if (key,kind,content,source,confidence)!=(expected,"experience",canonical,origin,CONFIDENCE):
        raise ValueError("Stored functional evidence differs")
    linked_observation(db,evidence)
    return evidence


def publish_verified(root,guardian,evidence,*,confirm,recheck):
    """Called by the protected controller after its independent report checks.

    recheck repeats exact evidence admission before publication. This internal
    Python interface is not a signature or protection against same-UID edits.
    """
    root=Path(root)
    key,source,content,sha=row_for(evidence)
    with managed_operation(root,guardian,action=READ_ACTION,approval_action=ACTION) as admission:
        guardian.require("learning.write")
        def check():
            admission()
            with guardian.lock:
                guardian.policy.require("learning.write")
        check()
        recheck()
        check()
        if not textual.confirm_exact_evidence("Registrar resultado funcional pendente; sem gravar memória",
                                              evidence,content,confirm):
            raise PermissionError("Explicit functional observation confirmation required")
        recheck()
        check()
        textual.require_evidence_unchanged(evidence,content)
        epoch=guardian.epoch
        scope="developer-functional:"+sha
        token=guardian.approve(ACTION,scope)
        guardian.require(ACTION,scope=scope,approval=token)
        check()
        with guardian.authorized_publication(epoch,(READ_ACTION,"learning.write")):
            with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=rw",uri=True,timeout=0.75)) as db,db:
                db.execute("BEGIN IMMEDIATE")
                check()
                textual.require_evidence_unchanged(evidence,content)
                # Link precisely the evidence whose digest authorized publication.
                linked_observation(db,json.loads(content))
                row=db.execute("SELECT kind,content,source,confidence,state FROM learning_proposals WHERE id=?",
                               (key,)).fetchone()
                if row is None:
                    if db.execute("SELECT count(*) FROM learning_proposals WHERE source LIKE ?",
                                  (PREFIX+"%",)).fetchone()[0]>=MAX_RECORDS:
                        raise ValueError("Functional evidence capacity reached")
                    db.execute("INSERT INTO learning_proposals VALUES (?,?,?,?,?,'pending',?,NULL,NULL)",
                               (key,"experience",content,source,CONFIDENCE,now()))
                    state,created="pending",True
                else:
                    if tuple(row[:4])!=("experience",content,source,CONFIDENCE) or row[4] not in {
                            "pending","approved","rejected"}:
                        raise PermissionError("Existing functional evidence differs")
                    state,created=row[4],False
                check()
        check()
    return {"id":key,"evidence_sha256":sha,"state":state,"created":created,
            "memory_written_by_operation":False,"authorization_to_execute":False}


def approved_context(root,guardian,*,model_identity,paths):
    """Explicit read-only advisory retrieval. No automatic prompt injection."""
    if (not isinstance(paths,list) or not 1<=len(paths)<=2
            or any(not isinstance(p,str) or p not in cognition.ALLOWED_PATHS for p in paths)
            or len(set(paths))!=len(paths)):
        raise ValueError("Invalid advisory scope")
    root=Path(root)
    with managed_operation(root,guardian,action=READ_ACTION) as check:
        guardian.require("learning.read")
        guardian.require("memory.read")
        with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=ro",uri=True,timeout=0.75)) as db:
            # Keep proposals, linked observations and active memories in one snapshot.
            db.execute("BEGIN")
            rows=db.execute("SELECT id,kind,content,source,confidence,state FROM learning_proposals "
                            "WHERE source LIKE ? ORDER BY created_at DESC,id LIMIT ?",
                            (PREFIX+"%",MAX_RECORDS+1)).fetchall()
            if len(rows)>MAX_RECORDS:
                raise ValueError("Functional evidence capacity exceeded")
            counts={"pending":0,"approved":0,"rejected":0}
            items=[]
            for key,kind,content,source,confidence,state in rows:
                check()
                evidence=verify_stored_functional(key,kind,content,source,confidence,db)
                if state not in counts:
                    raise ValueError("Invalid functional review state")
                if evidence["model_identity"]!=model_identity or evidence["paths"]!=sorted(paths):
                    continue
                counts[state]+=1
                if state!="approved" or len(items)>=5:
                    continue
                memory=db.execute("SELECT content,source FROM memories WHERE id=? AND "+active_clause(db),(key,)).fetchone()
                if memory is None:
                    continue
                if tuple(memory)!=(content,"learning:"+key):
                    raise ValueError("Functional memory content mismatch")
                items.append({"id":key,"evidence":evidence})
        check()
        guardian.policy.require("learning.read")
        guardian.policy.require("memory.read")
        return {"review_counts":counts,"approved_advisory":items,
                "automatic_ranking":False,"authorization_to_execute":False}


MAX_REUSE = 2
REACTION_ADVISORY = "Prior reaction-removal fix passed full-stack validation; preserve the unselected side."


def reuse_ids(ids):
    if (not isinstance(ids,(list,tuple)) or not 1<=len(ids)<=MAX_REUSE
            or any(not isinstance(key,str) or str(UUID(key))!=key for key in ids)
            or len(set(ids))!=len(ids)):
        raise ValueError("One or two distinct approved experience IDs required")
    return sorted(ids)


def select_reuse(root,guardian,*,ids,model_identity,model_profile_sha256,paths):
    """Select exact active approved records; emit fixed advisory, never raw memory."""
    keys=reuse_ids(ids)
    if (not isinstance(model_profile_sha256,str) or not SHA.fullmatch(model_profile_sha256)
            or not isinstance(paths,list) or not 1<=len(paths)<=2
            or any(not isinstance(p,str) or p not in cognition.ALLOWED_PATHS for p in paths)
            or paths!=sorted(set(paths))):
        raise ValueError("Invalid reuse scope")
    root=Path(root)
    with managed_operation(root,guardian,action=READ_ACTION) as check:
        guardian.require("learning.read")
        guardian.require("memory.read")
        entries=[]
        with closing(sqlite3.connect((root/"nexus.db").as_uri()+"?mode=ro",uri=True,timeout=0.75)) as db:
            db.execute("BEGIN")
            for key in keys:
                check()
                row=db.execute("SELECT id,kind,content,source,confidence,state FROM learning_proposals WHERE id=?",
                               (key,)).fetchone()
                if row is None or row[5]!="approved":
                    raise PermissionError("Experience is not approved")
                evidence=verify_stored_functional(*row[:5],db)
                if (evidence["model_identity"]!=model_identity
                        or evidence["model_profile_sha256"]!=model_profile_sha256
                        or evidence["paths"]!=paths):
                    raise PermissionError("Experience scope or reviewed model profile differs")
                memory=db.execute("SELECT content,source FROM memories WHERE id=? AND "+active_clause(db),
                                  (key,)).fetchone()
                if memory is None or tuple(memory)!=(row[2],"learning:"+key):
                    raise PermissionError("Active approved experience unavailable")
                lesson=("A prior correction in these files passed the selected full-stack gate. "
                        "Check the current defect independently; do not reuse old edits blindly.")
                if paths==["apps/desktop/src/chatReactions.ts"]:
                    lesson=REACTION_ADVISORY
                entries.append({"id":key,"evidence_sha256":digest(cognition.canonical(evidence)),
                                "advisory":lesson})
        check()
        guardian.policy.require("learning.read")
        guardian.policy.require("memory.read")
    return {"version":1,"entries":entries,"authorization_to_execute":False}


def reuse_receipt(context):
    """Compact provenance for observations; exact prompt hash is stored separately."""
    return {"ids":[entry["id"] for entry in context["entries"]],
            "context_sha256":digest(cognition.canonical(context))}


def validate_reuse_receipt(receipt):
    if (not isinstance(receipt,dict) or set(receipt)!={"ids","context_sha256"}
            or not isinstance(receipt["ids"],list) or reuse_ids(receipt["ids"])!=receipt["ids"]
            or not isinstance(receipt["context_sha256"],str) or not SHA.fullmatch(receipt["context_sha256"])):
        raise ValueError("Invalid experience reuse receipt")
    return receipt
