import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest

from nexus import selfdev_artifact_retention as retention
from nexus.selfdev_startup_artifacts import _digest
from nexus.selfdev_process import ProcessReport


@pytest.fixture
def case(tmp_path):
    path = tmp_path/'startup.db'
    with sqlite3.connect(path) as db:
        db.executescript("""CREATE TABLE selfdev_startup (session TEXT PRIMARY KEY,revision TEXT NOT NULL,
            state TEXT NOT NULL,started TEXT NOT NULL,ended TEXT,checks TEXT NOT NULL DEFAULT '{}');
            CREATE TABLE selfdev_startup_artifacts (session TEXT NOT NULL,revision TEXT NOT NULL,name TEXT NOT NULL,
            outcome TEXT NOT NULL,returncode INTEGER,output BLOB NOT NULL,truncated INTEGER NOT NULL,
            digest TEXT NOT NULL,PRIMARY KEY(session,name));""")
        ids = []
        for i in range(23):
            session = str(uuid4())
            ids.append(session)
            date = f'2026-11-{i+1:02d}T12:00:00+00:00'
            db.execute('INSERT INTO selfdev_startup VALUES (?,?,?,?,?,?)',
                       (session,'a'*40,'failed',date,date,'{"backend":"failed"}'))
            report = ProcessReport('failed',1,b'private log')
            db.execute('INSERT INTO selfdev_startup_artifacts VALUES (?,?,?,?,?,?,?,?)',
                       (session,'a'*40,'python-tests','failed',1,report.output,0,
                        _digest(session,'a'*40,'python-tests',report)))
    def connect(*, readonly=False):
        db = sqlite3.connect(path.as_uri() + ('?mode=ro' if readonly else '?mode=rw'), uri=True)
        db.row_factory = sqlite3.Row
        return db
    class Guard:
        allowed = {retention.ACTION, retention.READ_ACTION}
        def require(self, action):
            if action not in self.allowed:
                raise PermissionError('denied')
    return path, SimpleNamespace(_connect=connect), Guard(), ids


def run(case, **kwargs):
    return retention.retire_artifacts(case[1], case[2], **kwargs)


def count(case):
    with sqlite3.connect(case[0]) as db:
        return db.execute('SELECT COUNT(*) FROM selfdev_startup_artifacts').fetchone()[0]


def test_plan_readonly_and_confirmed_retirement(case):
    plan = run(case)
    assert not plan['applied'] and count(case)==23
    assert [r['session'] for r in plan['entries']]==case[3][:3]
    assert plan['raw_bytes']==33 and 'output' not in plan['entries'][0]
    result = run(case, expected_plan_sha256=plan['plan_sha256'])
    assert result['retired']==3 and count(case)==20
    with sqlite3.connect(case[0]) as db:
        assert db.execute('SELECT COUNT(*) FROM selfdev_startup').fetchone()[0]==23
        assert db.execute('SELECT digest,outcome,returncode,size FROM selfdev_startup_artifact_retired WHERE session=?',
                          (case[3][0],)).fetchone()==(plan['entries'][0]['digest'],'failed',1,11)
    assert run(case)['entries']==[]


def test_stale_plan_never_reused(case):
    plan=run(case,limit=1)
    run(case,limit=1,expected_plan_sha256=plan['plan_sha256'])
    with pytest.raises(ValueError,match='changed'):
        run(case,limit=1,expected_plan_sha256=plan['plan_sha256'])
    assert count(case)==22


def test_corrupt_artifact_denied(case):
    with sqlite3.connect(case[0]) as db:
        db.execute('UPDATE selfdev_startup_artifacts SET output=? WHERE session=?',(b'fake',case[3][0]))
    with pytest.raises(ValueError,match='digest'):
        run(case)
    assert count(case)==23


def test_running_session_denied(case):
    with sqlite3.connect(case[0]) as db:
        db.execute("UPDATE selfdev_startup SET state='running',ended=NULL WHERE session=?",(case[3][-1],))
    with pytest.raises(PermissionError,match='running'):
        run(case)
    assert count(case)==23


@pytest.mark.parametrize('action',[retention.ACTION,retention.READ_ACTION])
def test_separate_permissions(case,action):
    case[2].allowed={retention.ACTION,retention.READ_ACTION}-{action}
    with pytest.raises(PermissionError):
        run(case)
    assert count(case)==23


def test_revocation_rolls_back_all_changes(case):
    plan=run(case)
    calls=[]
    def check():
        calls.append(1)
        if len(calls)>13:
            raise PermissionError('revoked')
    with pytest.raises(PermissionError,match='revoked'):
        run(case,expected_plan_sha256=plan['plan_sha256'],check=check)
    assert count(case)==23
    with sqlite3.connect(case[0]) as db:
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='selfdev_startup_artifact_retired'").fetchone()


@pytest.mark.parametrize('limit',[0,65,True])
def test_limit(case,limit):
    with pytest.raises(ValueError):
        run(case,limit=limit)


def test_wrong_digest(case):
    with pytest.raises(ValueError,match='changed'):
        run(case,expected_plan_sha256='0'*64)
    assert count(case)==23
