from pathlib import Path
from uuid import uuid4
import os

import pytest

from nexus import selfdev_worker_results as exchange
from nexus.selfdev_startup_summary import LIMIT, MAX_BYTES


def report(**changes):
    return dict(session=str(uuid4()), revision='a'*40, state='incomplete',
                started='2026-11-30T12:00:00+00:00', ended='2026-11-30T12:00:01+00:00',
                checks={'backend':'passed'}, **changes)


@pytest.fixture
def export(tmp_path, monkeypatch):
    root = tmp_path/'export'
    root.mkdir(mode=0o750)
    root.chmod(0o2750)
    uid = os.getuid() or 1000
    monkeypatch.setattr(exchange.os, 'getresuid', lambda: (uid,)*3)
    # The export ancestor policy is exercised separately in a real UID test.
    monkeypatch.setattr(exchange, '_directory', lambda path, worker: (Path(path), root.stat().st_gid))
    return root, uid


def test_atomic_summary_without_logs(export):
    root, uid = export
    row = report(output='private', path='/secret')
    exchange.publish_results([row], worker_uid=uid, authorize=lambda: None, root=root)
    file = root/exchange.NAME
    assert file.stat().st_mode & 0o777 == 0o640
    assert 'private' not in file.read_text() and '/secret' not in file.read_text()
    assert [p.name for p in root.iterdir()] == [exchange.NAME]


def test_revocation_preserves_prior_publication(export):
    root, uid = export
    exchange.publish_results([report()], worker_uid=uid, authorize=lambda: None, root=root)
    prior = (root/exchange.NAME).read_bytes()
    calls = []
    def authorize():
        calls.append(1)
        if len(calls) == 2:
            raise PermissionError('Revoked')
    with pytest.raises(PermissionError):
        exchange.publish_results([report()], worker_uid=uid, authorize=authorize, root=root)
    assert (root/exchange.NAME).read_bytes() == prior
    assert len(list(root.iterdir())) == 1


@pytest.mark.parametrize('kind',['symlink','hardlink','mode','oversized'])
def test_unsafe_export_denied(export, kind):
    root, _ = export
    # In this fixture the real owner is the executing test UID.
    uid = os.getuid()
    target = root/exchange.NAME
    if kind == 'symlink':
        outside = root.parent/'outside'
        outside.write_text('[]')
        target.symlink_to(outside)
    else:
        target.write_bytes(b'[]' if kind != 'oversized' else b'x'*(MAX_BYTES+1))
        target.chmod(0o640 if kind != 'mode' else 0o666)
        if kind == 'hardlink':
            os.link(target, root.parent/'other')
    with pytest.raises((OSError,ValueError)):
        exchange.read_results(worker_uid=uid, root=root)


def test_conflicting_session_and_limit():
    row = report()
    assert exchange.merge_results([row],[row]) == [row]
    with pytest.raises(ValueError):
        exchange.merge_results([row],[dict(row, revision='b'*40)])
    assert len(exchange.merge_results([report() for _ in range(LIMIT)], [report() for _ in range(LIMIT)])) == LIMIT
