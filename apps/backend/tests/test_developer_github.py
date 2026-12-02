import asyncio
from unittest.mock import AsyncMock
import pytest
from nexus import developer_github as gh
from nexus.developer import DeveloperStore


def issue(reference="Owner/Repo:issue:7"):
    return {"url": gh.endpoint_for(reference), "number": 7, "title": "Example", "body": "text", "state": "closed"}


@pytest.mark.parametrize("value", ["https://evil.test:issue:7", "owner/../repo:issue:7", "owner/repo:issue:0", "owner/repo:issue:7?x", "owner/repo:pull:7"])
def test_invalid_reference(value):
    with pytest.raises(ValueError):
        gh.endpoint_for(value)


def test_record_normalization_and_mismatch():
    ref = "Owner/Repo:issue:7"
    record = gh.normalize_record(ref, issue(ref))
    assert record["source"] == "github:owner/repo:issue:7"
    assert "state" not in record
    for payload in (dict(issue(ref), number=8), dict(issue(ref), pull_request={}),
                    dict(issue(ref), url="https://evil.test"), dict(issue(ref), body="x"*15001)):
        with pytest.raises(ValueError):
            gh.normalize_record(ref, payload)


def test_release_and_review():
    for ref, payload in [
        ("owner/repo:review:7", {"number": 7, "title": "PR", "merged": True}),
        ("owner/repo:release:7", {"id": 7, "name": None, "tag_name": "v1", "draft": False})]:
        record = gh.normalize_record(ref, dict(payload, url=gh.endpoint_for(ref), body=None))
        assert record["kind"] in {"review", "release"}
        assert "merged" not in record and "draft" not in record


def test_import_idempotent_without_approval(tmp_path):
    db = tmp_path / "dev.db"
    db.touch()
    store = DeveloperStore(db)
    ref = "owner/repo:review:7"
    record = gh.normalize_record(ref, {"url":gh.endpoint_for(ref), "number":7,
                                     "title":"PR", "body":"text", "merged":True})
    first = store.import_external_draft(record)
    assert first["state"] == "draft" and first["imported"]
    with pytest.raises(PermissionError):
        store.approved_review(first["id"])
    store.change(first["id"], "open", "")
    second = store.import_external_draft(record)
    assert second == {"id":first["id"], "state":"open", "imported":False}
    with pytest.raises(ValueError):
        store.import_external_draft(dict(record, title="changed"))


def test_transport_fixed_and_revoked(monkeypatch):
    ref = "owner/repo:issue:7"
    calls = []
    class Guardian:
        def approve(self, action, scope):
            calls.append((action, scope))
            return "approval"
    class Transport:
        def __init__(self, endpoint):
            assert endpoint == gh.endpoint_for(ref)
        request = AsyncMock(return_value=issue(ref))
    monkeypatch.setattr(gh, "ExternalTransport", Transport)
    assert asyncio.run(gh.fetch_record(ref, Guardian(), lambda: None))["kind"] == "issue"
    assert calls == [("network.external", gh.endpoint_for(ref))]
    def deny():
        raise PermissionError("stopped")
    with pytest.raises(PermissionError):
        asyncio.run(gh.fetch_record(ref, Guardian(), deny))
    assert len(calls) == 1
