from contextlib import contextmanager, nullcontext
import json
from pathlib import Path

import pytest

from nexus import operational_history as history

SESSION = "1"*32
NOW = 1680000
METRICS = {key: 100 for key in history.METRICS}


def put(root, **overrides):
    values = dict(session=SESSION, version="1.0.0", now=NOW, metrics=METRICS,
                  signals=[], database="ok", publication=nullcontext)
    values.update(overrides)
    history.record(root, **values)


def test_aggregation_and_restart(tmp_path):
    put(tmp_path)
    put(tmp_path, now=NOW+60, metrics={**METRICS, "rss_bytes": 200, "gpu_used_mib": None},
        signals=["backend_rss_growth"], database="needs_review")
    put(tmp_path, session="2"*32)
    rows = history.read_history(tmp_path, NOW+60)
    assert len(rows) == 2
    first = next(row for row in rows if row["session"] == SESSION)
    assert first["count"] == 2
    assert first["metrics"]["rss_bytes"] == [100, 200]
    assert first["metrics"]["gpu_used_mib"] == [100, 100]
    assert first["signals"] == ["backend_rss_growth"]
    assert first["database"] == ["needs_review", "ok"]
    assert (tmp_path / history.NAME).stat().st_mode & 0o777 == 0o600


def test_retention(tmp_path):
    put(tmp_path)
    later = NOW + 168*3600
    assert history.read_history(tmp_path, later) == []
    put(tmp_path, now=later)
    assert len(json.loads((tmp_path/history.NAME).read_text())) == 1


def test_retention_capacity(tmp_path, monkeypatch):
    monkeypatch.setattr(history, "MAX_ROWS", 2)
    for i in range(3):
        put(tmp_path, session=f"{i:032x}")
    assert len(history.read_history(tmp_path, NOW)) == 2


def test_revoked_publication_preserves_previous(tmp_path):
    put(tmp_path)
    before = (tmp_path/history.NAME).read_bytes()
    @contextmanager
    def revoked():
        raise PermissionError("revoked")
        yield
    with pytest.raises(PermissionError):
        put(tmp_path, publication=revoked)
    assert (tmp_path/history.NAME).read_bytes() == before
    assert not list(tmp_path.glob(".operational-history-*"))


@pytest.mark.parametrize("bad", [b"invalid json", b'[{"session":"secret"}]', b"x"* (history.MAX_BYTES+1)])
def test_invalid_history_not_overwritten(tmp_path, bad):
    target = tmp_path/history.NAME
    target.write_bytes(bad)
    target.chmod(0o600)
    with pytest.raises(ValueError):
        put(tmp_path)
    assert target.read_bytes() == bad


def test_symlink_rejected(tmp_path):
    target = tmp_path/"other"
    target.write_text("unchanged")
    (tmp_path/history.NAME).symlink_to(target)
    with pytest.raises(OSError):
        put(tmp_path)
    assert target.read_text() == "unchanged"


def test_insecure_permissions_rejected(tmp_path):
    target = tmp_path/history.NAME
    target.write_text("[]")
    target.chmod(0o644)
    with pytest.raises(PermissionError):
        put(tmp_path)


def test_backward_clock_does_not_delete_evidence(tmp_path):
    put(tmp_path)
    before = (tmp_path/history.NAME).read_bytes()
    with pytest.raises(ValueError, match="clock"):
        put(tmp_path, now=NOW-3600)
    assert (tmp_path/history.NAME).read_bytes() == before


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_bad_metric(tmp_path, value):
    with pytest.raises(ValueError):
        put(tmp_path, metrics={**METRICS, "fds": value})


def test_old_history_preserves_unknown_tree_metrics(tmp_path):
    put(tmp_path)
    path = tmp_path/history.NAME
    rows = json.loads(path.read_text())
    rows[0]["metrics"] = {key: rows[0]["metrics"][key] for key in history.LEGACY_METRICS}
    path.write_text(json.dumps(rows))
    first = history.read_history(tmp_path, NOW)[0]
    assert first["metrics"]["desktop_tree_rss_bytes"] is None
    assert first["metrics"]["rss_bytes"] == [100, 100]
    put(tmp_path)
    assert history.read_history(tmp_path, NOW)[0]["count"] == 2


@pytest.mark.parametrize("raw",[
    b'[{"count":1,"count":2}]',
    b'[{"metrics":{"fds":[0,NaN]}}]',
    b'['*9+b'0'+b']'*9,
    b'[{"hour":1.0}]',
])
def test_history_rejects_ambiguous_json(tmp_path,raw):
    target=tmp_path/history.NAME
    target.write_bytes(raw)
    target.chmod(0o600)
    with pytest.raises(ValueError,match="Invalid diagnostic history JSON"):
        put(tmp_path)
    assert target.read_bytes()==raw


def test_history_rejects_replaced_snapshot(tmp_path,monkeypatch):
    from nexus import history_evidence
    put(tmp_path)
    target=tmp_path/history.NAME
    replacement=tmp_path/"replacement"
    replacement.write_bytes(target.read_bytes())
    replacement.chmod(0o600)
    original=history_evidence.os.stat
    def replace_at_check(path,*args,**kwargs):
        if path==history.NAME and replacement.exists():
            replacement.replace(target)
        return original(path,*args,**kwargs)
    monkeypatch.setattr(history_evidence.os,"stat",replace_at_check)
    with pytest.raises(ValueError,match="Diagnostic evidence changed"):
        history.read_history(tmp_path,NOW)
