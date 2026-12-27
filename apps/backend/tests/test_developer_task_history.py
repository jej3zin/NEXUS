"""Exact record state and events share the existing guarded read snapshot."""
import json
import sqlite3
from contextlib import contextmanager, closing
from uuid import UUID
import pytest
from fastapi import HTTPException
from nexus import developer_api

def test_task_history_exact_snapshot(monkeypatch):
    key = "12345678-1234-1234-1234-123456789abc"
    other = "12345678-1234-1234-1234-123456789abd"
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.executescript("CREATE TABLE developer_records(id,kind,title,state);"
                         "CREATE TABLE developer_events(id,record_id,event,created_at);")
        db.executemany("INSERT INTO developer_records VALUES (?,?,?,?)",
                       [(key,"issue","Local task","draft"),(other,"issue","Other","closed")])
        db.executemany("INSERT INTO developer_events VALUES (?,?,?,?)",
                       [(key,key,"created","1"),(other,other,"private-other","2")])
        @contextmanager
        def snapshot(request):
            yield db
        monkeypatch.setattr(developer_api,"read_database",snapshot)
        result = json.loads(developer_api.history(UUID(key),object(),20,0).body)
        assert result["record"] == {"id":key,"kind":"issue","title":"Local task","state":"draft"}
        assert result["authorization_to_execute"] is False
        assert [event["record_id"] for event in result["items"]] == [key]
        db.execute("UPDATE developer_records SET state='open' WHERE id=?",(key,))
        assert json.loads(developer_api.history(UUID(key),object(),20,0).body)["record"]["state"] == "open"
        with pytest.raises(HTTPException) as exc:
            developer_api.history(UUID("00000000-0000-0000-0000-000000000000"),object(),20,0)
        assert exc.value.status_code == 404
