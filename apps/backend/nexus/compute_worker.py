"""Bounded stdio worker for the nexus-compute-v1 OpenSSH subsystem."""
import hashlib
import json
import os
import signal
import select
import sqlite3
import sys
from time import monotonic_ns, time
from uuid import UUID
from contextlib import closing

from nexus.local_credentials import data_root, private_lock, token_directory

PROTOCOL = "sha256-v1"
ROUNDS = 64
BLOCK = bytes(256 * 1024)
EXPECTED = "080acf35a507ac9849cfcba47dc2ad83e01b75663a516279c8b9d243b719643e"


def run_job(root, job, disconnected):
    with token_directory(root, create=True) as directory, private_lock(directory, ".compute-slot"):
        with closing(sqlite3.connect(root / "compute-receipts.sqlite3")) as db:
            db.execute("CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, started INTEGER NOT NULL, elapsed INTEGER)")
            row = db.execute("SELECT elapsed FROM receipts WHERE id=?", (job,)).fetchone()
            if row:
                if row[0] is None:
                    raise ValueError("interrupted")
                return {"protocol": PROTOCOL, "id": job, "elapsed_ns": row[0]}
            now = int(time())
            if db.execute("SELECT count(*) FROM receipts WHERE started>=?", (now-60,)).fetchone()[0] >= 12:
                raise ValueError("quota")
            if db.execute("SELECT count(*) FROM receipts").fetchone()[0] >= 10000:
                raise ValueError("capacity")
            with db:
                db.execute("INSERT INTO receipts VALUES (?,?,NULL)", (job, now))
            started = monotonic_ns()
            hasher = hashlib.sha256()
            for _ in range(ROUNDS):
                if disconnected():
                    raise ValueError("interrupted")
                hasher.update(BLOCK)
            digest = hasher.hexdigest()
            if digest != EXPECTED:
                raise RuntimeError("invalid benchmark result")
            elapsed = max(1, monotonic_ns() - started)
            with db:
                db.execute("UPDATE receipts SET elapsed=? WHERE id=?", (elapsed, job))
            return {"protocol": PROTOCOL, "id": job, "elapsed_ns": elapsed}


def main():
    os.umask(0o077)
    try:
        if not select.select([sys.stdin], [], [], 5)[0]:
            return 1
        # Exactly one line and one job. A client keeps the channel open until the response.
        signal.alarm(10)
        raw = sys.stdin.buffer.readline(129)
        if len(raw) > 128 or not raw.endswith(b"\n"):
            raise ValueError("invalid")
        message = json.loads(raw)
        job = str(UUID(message["id"]))
        if message != {"protocol": PROTOCOL, "id": job}:
            raise ValueError("invalid")
        root = data_root()
        def disconnected():
            return (os.path.lexists(root / "compute-disabled")
                    or bool(select.select([sys.stdin], [], [], 0)[0]))
        if disconnected():
            raise ValueError("interrupted")
        result = run_job(root, job, disconnected)
        print(json.dumps(result), flush=True)
    except BlockingIOError:
        print('{"error":"busy"}', flush=True)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        code = str(exc)
        print(json.dumps({"error": code if code in {"interrupted","quota","capacity"} else "invalid"}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
