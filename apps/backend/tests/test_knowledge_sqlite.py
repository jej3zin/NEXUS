import json
from pathlib import Path
import sqlite3
import subprocess

import pytest

from nexus import knowledge_sqlite as ks


def make_db(tmp_path, sql):
    path = tmp_path / "test.sqlite3"
    with sqlite3.connect(path) as conn:
        conn.executescript(sql)
    return path


def test_worker_reads_ordinary_rows_without_writing(tmp_path):
    path = make_db(tmp_path, "CREATE TABLE records(id, content, source); INSERT INTO records VALUES(1,'Ciência','https://example.org'),(2,NULL,'x');")
    before = path.read_bytes()
    result = [json.loads(r) for r in ks._read_rows(path)]
    assert result == [dict(id=1, content="Ciência", source="https://example.org"), dict(id=2, content=None, source="x")]
    assert path.read_bytes() == before
    assert len(list(tmp_path.iterdir())) == 1


@pytest.mark.parametrize("sql", [
    "CREATE TABLE other(id);",
    "CREATE TABLE other(id); CREATE VIEW records AS SELECT * FROM other;",
    "CREATE TABLE records(id, generated AS (id+1)); INSERT INTO records(id) VALUES(1);",
    "CREATE TABLE records(content); INSERT INTO records VALUES(x'0102');",
    "CREATE TABLE records(content); INSERT INTO records VALUES(1e999);",
    "CREATE TABLE records(content); INSERT INTO records VALUES(printf('%13000s','x'));",
])
def test_worker_rejects_unsupported_schema_or_values(tmp_path, sql):
    with pytest.raises((ValueError, sqlite3.Error)):
        list(ks._read_rows(make_db(tmp_path, sql)))


def test_worker_limits(tmp_path, monkeypatch):
    path = make_db(tmp_path, "CREATE TABLE records(id); INSERT INTO records VALUES(1),(2);")
    monkeypatch.setattr(ks, "MAX_RECORDS", 1)
    with pytest.raises(ValueError):
        list(ks._read_rows(path))
    monkeypatch.setattr(ks, "MAX_RECORDS", 10000)
    monkeypatch.setattr(ks, "MAX_OUTPUT", 5)
    with pytest.raises(ValueError):
        list(ks._read_rows(path))


def test_header_rejects_wal_and_invalid(tmp_path):
    data = make_db(tmp_path, "CREATE TABLE records(id);").read_bytes()
    ks._check_header(data)
    for bad in (b"invalid", data[:18]+b"\x02\x02"+data[20:]):
        with pytest.raises(ValueError):
            ks.preview_bytes(bad)


def test_missing_sandbox_fails_closed(tmp_path, monkeypatch):
    data = make_db(tmp_path, "CREATE TABLE records(id);").read_bytes()
    monkeypatch.setattr(ks, "TOOLS", (str(tmp_path / "absent"),))
    with pytest.raises(RuntimeError):
        ks.preview_bytes(data)


def test_worker_failure_discards_partial_output(tmp_path, monkeypatch):
    data = make_db(tmp_path, "CREATE TABLE records(id);").read_bytes()
    monkeypatch.setattr(ks, "TOOLS", ("/usr/bin/true",)*3)
    def fail(command, **kwargs):
        assert "--unshare-all" in command and "--ro-bind" in command
        kwargs["stdout"].write(b'{"id":1}\n')
        raise subprocess.CalledProcessError(1, command)
    monkeypatch.setattr(ks.subprocess, "run", fail)
    with pytest.raises(RuntimeError):
        ks.preview_bytes(data)


@pytest.mark.skipif(not all(Path(p).is_file() for p in ks.TOOLS), reason="sandbox tools unavailable")
def test_real_sandbox(tmp_path):
    data = make_db(tmp_path, "CREATE TABLE records(id); INSERT INTO records VALUES(1);").read_bytes()
    assert ks.preview_bytes(data) == b'{"id":1}\n'
