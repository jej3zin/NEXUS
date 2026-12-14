"""Read-only SQLite knowledge preview in a bounded Linux subprocess."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile

MAX_BYTES = 8 * 1024 * 1024
MAX_OUTPUT = 16 * 1024 * 1024
MAX_RECORDS = 10_000
MAX_RECORD_CHARS = 12_000
TOOLS = ("/usr/bin/bwrap", "/usr/bin/prlimit", "/usr/bin/python3")


def _check_header(data):
    if (not isinstance(data, bytes) or not 100 <= len(data) <= MAX_BYTES
            or not data.startswith(b"SQLite format 3\x00") or data[18:20] != b"\x01\x01"):
        raise ValueError("Expected standalone rollback-journal SQLite database")


def _read_rows(path):
    """Worker only: never call on untrusted files outside the sandbox."""
    conn = sqlite3.connect(Path(path).absolute().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024 * 1024)
        conn.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 128)
        conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        conn.execute("PRAGMA query_only=ON")
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA temp_store=MEMORY")
        tables = [r for r in conn.execute("PRAGMA main.table_list") if r[1] == "records"]
        if len(tables) != 1 or tables[0][2] != "table":
            raise ValueError("Expected ordinary records table")
        columns = list(conn.execute("PRAGMA main.table_xinfo('records')"))
        if not columns or any(r[6] != 0 for r in columns):
            raise ValueError("Generated or hidden columns are unsupported")

        def authorize(action, arg1, arg2, db, origin):
            if origin is None and (action == sqlite3.SQLITE_SELECT or
                    (action == sqlite3.SQLITE_READ and db == "main" and arg1 == "records")):
                return sqlite3.SQLITE_OK
            return sqlite3.SQLITE_DENY

        conn.set_authorizer(authorize)
        steps = 0

        def progress():
            nonlocal steps
            steps += 1
            return int(steps > 5000)

        conn.set_progress_handler(progress, 1000)
        cur = conn.execute('SELECT * FROM main."records" LIMIT 10001')
        names = [item[0] for item in cur.description]
        total = 0
        for index, row in enumerate(cur, 1):
            if index > MAX_RECORDS or any(isinstance(v, bytes) for v in row):
                raise ValueError("SQLite record limit or unsupported BLOB")
            encoded = json.dumps(dict(zip(names, row)), ensure_ascii=False,
                                 sort_keys=True, separators=(",", ":"), allow_nan=False)
            if len(encoded) > MAX_RECORD_CHARS:
                raise ValueError("SQLite record exceeds character limit")
            line = encoded.encode("utf-8") + b"\n"
            total += len(line)
            if total > MAX_OUTPUT:
                raise ValueError("SQLite output exceeds byte limit")
            yield line
    finally:
        conn.close()


def preview_bytes(data):
    """Return bounded JSONL output only after a successful sandboxed worker exit."""
    _check_header(data)
    if not all(Path(p).is_file() for p in TOOLS):
        raise RuntimeError("SQLite preview requires bubblewrap, util-linux and system Python")
    with TemporaryDirectory(prefix="nexus-sqlite-") as temp, TemporaryFile() as output:
        source = Path(temp) / "input.sqlite3"
        source.write_bytes(data)
        command = [TOOLS[0], "--unshare-all", "--die-with-parent", "--new-session",
                   "--cap-drop", "ALL", "--clearenv", "--ro-bind", "/usr", "/usr",
                   "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
                   "--ro-bind", str(source), "/input.sqlite3", "--ro-bind",
                   str(Path(__file__).resolve()), "/worker.py", "--chdir", "/",
                   "--setenv", "PATH", "/usr/bin", "--setenv", "LC_ALL", "C.UTF-8",
                   "--", TOOLS[1], "--as=268435456", "--cpu=4", "--fsize=16777216",
                   "--nofile=32", "--", TOOLS[2], "-I", "-B", "/worker.py"]
        try:
            subprocess.run(command, stdin=subprocess.DEVNULL, stdout=output,
                           stderr=subprocess.DEVNULL, check=True, timeout=10,
                           env={"PATH": "/usr/bin", "LC_ALL": "C.UTF-8"})
        except (subprocess.SubprocessError, OSError) as error:
            raise RuntimeError("SQLite sandbox or worker failed; no preview returned") from error
        output.seek(0)
        result = output.read(MAX_OUTPUT + 1)
        if not result or len(result) > MAX_OUTPUT:
            raise ValueError("Empty or oversized SQLite preview")
        return result


if __name__ == "__main__":
    try:
        for record in _read_rows("/input.sqlite3"):
            sys.stdout.buffer.write(record)
    except (sqlite3.Error, ValueError, OSError, UnicodeError):
        sys.exit(1)
