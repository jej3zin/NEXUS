"""Issue lifecycle: managed metadata API and real local Git linkage."""
from contextlib import closing
import sqlite3

import pytest

from nexus import developer_issues as issues
from nexus.developer import DeveloperStore
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_records_api import api, post, change, HEADERS, PREFIX
from test_developer_workspace import draft, invoke


def create_issue(api):
    response = post(api, "/records", {"kind":"issue","title":"Issue fixture","body":"Local"})
    assert response.status_code == 201
    return response.json()["id"]


def metadata(api, key):
    response = api[0].get(PREFIX+"/records",headers=HEADERS)
    assert response.status_code == 200
    return next(row for row in response.json()["items"] if row["id"] == key)["issue"]


def priority(api, key, value, revision):
    return post(api, f"/records/{key}/priority", {"priority":value,"expected_revision":revision})


def test_priority_revision_and_persistence(api):
    key = create_issue(api)
    first = metadata(api,key)
    assert first["priority"] == "normal" and first["commit_links"] == []
    result = priority(api,key,"critical",first["revision"])
    assert result.status_code == 200
    assert result.json()["authorization_to_execute"] is False
    second = metadata(api,key)
    assert second["priority"] == "critical" and second["revision"] != first["revision"]
    assert priority(api,key,"low",first["revision"]).status_code == 409
    assert priority(api,key,"critical",second["revision"]).json()["revision"] == second["revision"]
    assert metadata(api,key) == second


def test_priority_rejects_invalid_and_extra_fields(api):
    key = create_issue(api)
    revision = metadata(api,key)["revision"]
    assert priority(api,key,"execute",revision).status_code == 422
    assert priority(api,key,"high","bad").status_code == 422
    assert post(api,f"/records/{key}/priority",{"priority":"high","expected_revision":revision,"confirmed":True}).status_code == 422
    assert metadata(api,key)["priority"] == "normal"


def test_priority_wrong_kind_and_revocation(api):
    key = post(api,"/records",{"kind":"review","title":"Review","body":""}).json()["id"]
    assert priority(api,key,"high","a"*64).status_code == 409
    key = create_issue(api)
    revision = metadata(api,key)["revision"]
    api[3].set_stopped(True)
    assert priority(api,key,"high",revision).status_code == 403
    api[3].set_stopped(False)
    assert metadata(api,key)["priority"] == "normal"


@pytest.fixture
def linked_issue(draft):
    root, owner, _, _, _ = draft
    head = invoke(draft)["commit_sha"]
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({issues.LINK_ACTION,issues.CLOSE_ACTION})))
    store = DeveloperStore(root/"nexus.db")
    key = store.create("issue","Local issue","Fixture")
    store.change(key,"open","")
    return root, owner, guardian, store, key, head


def link(fixture, confirm=lambda *a:True, head=None):
    root,_,guardian,_,key,actual=fixture
    return issues.human_operation(root,guardian,key,"link",workspace="fixture",head=head or actual,confirm=confirm)


def close_issue(fixture, confirm=lambda *a:True):
    root,_,guardian,_,key,_=fixture
    return issues.human_operation(root,guardian,key,"close",reason="Reviewed locally",confirm=confirm)


def test_real_commit_link_close_reopen_and_restore_projection(linked_issue,tmp_path):
    root,_,guardian,store,key,head=linked_issue
    result = link(linked_issue)
    assert result["commit_links"] == [{"workspace":"fixture","commit_sha":head}]
    assert result["authorization_to_execute"] is False
    with pytest.raises(ValueError,match="already linked"):
        link(linked_issue)
    result = close_issue(linked_issue)
    assert result["state"] == "closed" and not guardian.approvals
    store.change(key,"reopen","Follow-up")
    with closing(sqlite3.connect(root/"nexus.db")) as db:
        assert issues.issue_metadata(db,key)["commit_links"] == result["commit_links"]
        assert db.execute("SELECT state FROM developer_records WHERE id=?",(key,)).fetchone() == ("open",)
    from nexus.schema import initialize_schema
    restored=tmp_path/"restored.db"
    initialize_schema(restored)
    assert DeveloperStore(restored).restore(store.export()) == 1
    with closing(sqlite3.connect(restored)) as db:
        assert issues.issue_metadata(db,key)["commit_links"] == result["commit_links"]
        assert db.execute("SELECT state FROM developer_records WHERE id=?",(key,)).fetchone() == ("open",)


def test_human_refusal_and_stale_commit(linked_issue):
    *_,store,key,head=linked_issue
    with pytest.raises(PermissionError,match="confirmation"):
        link(linked_issue,confirm=lambda *a:False)
    with pytest.raises(PermissionError):
        link(linked_issue,head="f"*40,confirm=lambda *a:pytest.fail("stale commit"))
    with pytest.raises(PermissionError,match="confirmation"):
        close_issue(linked_issue,confirm=lambda *a:False)
    assert len(store.history(key)) == 2


def test_issue_history_change_invalidates_close(linked_issue):
    *_,store,key,head=linked_issue
    def change_during_confirmation(*args):
        store.change(key,"comment","New information")
        return True
    with pytest.raises(PermissionError,match="Issue changed"):
        close_issue(linked_issue,confirm=change_during_confirmation)
    assert store.list()[0]["state"] == "open"


def test_guardian_revocation_invalidates_link(linked_issue):
    _,owner,_,store,key,_=linked_issue
    def revoke(*args):
        owner.set_stopped(True)
        owner.set_stopped(False)
        return True
    with pytest.raises(PermissionError):
        link(linked_issue,confirm=revoke)
    assert len(store.history(key)) == 2


def test_ref_change_invalidates_link(linked_issue):
    root,_,_,store,key,_=linked_issue
    def mutate(*args):
        (root/"workspaces/fixture/.git/refs/heads/main").write_text("f"*40+"\n")
        return True
    with pytest.raises(PermissionError):
        link(linked_issue,confirm=mutate)
    assert len(store.history(key)) == 2


def test_http_close_denied_and_reopen_supported(api):
    key=create_issue(api)
    assert change(api,key,"open","draft").status_code == 200
    assert change(api,key,"close","open","reason").status_code == 422
    store=DeveloperStore(api[1]/"nexus.db")
    store.change(key,"close","Human fixture",confirmed=True)
    assert change(api,key,"reopen","closed","Follow-up").status_code == 200


def test_invalid_cli_never_opens_managed_state(monkeypatch):
    monkeypatch.setattr(issues,"open_managed_controller",lambda *a:pytest.fail("opened profile"))
    assert issues.main(["link","bad","fixture","a"*40]) == 1


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
@pytest.mark.parametrize("operation", ["link", "close"])
def test_issue_specific_policy_required(linked_issue, monkeypatch, replacement, phase, operation):
    root, _, guardian, store, key, _ = linked_issue
    action = issues.LINK_ACTION if operation == "link" else issues.CLOSE_ACTION
    before = store.history(key)
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(action)
        guardian.policy = Policy(allowed=frozenset(allowed),
            approval_required=frozenset({issues.LINK_ACTION, issues.CLOSE_ACTION} - {action}))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(name, **kwargs):
            require(name, **kwargs)
            if name == action:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda *a: pytest.fail("Unauthorized confirmation")) if phase == "entry" else (lambda *a: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        if operation == "link":
            link(linked_issue, confirm=confirm)
        else:
            close_issue(linked_issue, confirm=confirm)
    assert store.history(key) == before
    assert store.list()[0]["state"] == "open"
    with closing(sqlite3.connect(root/"nexus.db")) as db:
        assert issues.issue_metadata(db,key)["commit_links"] == []
