"""Internal SQLite online backup to a new trusted application-state path."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic

def snapshot_catalog(source, destination, *, cancelled, publication):
    """Caller must validate trusted paths and supply Guardian publication guard."""
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    deadline = monotonic() + 30
    def check(*args):
        if cancelled():
            raise PermissionError("Catalog snapshot cancelled")
        if monotonic() >= deadline:
            raise TimeoutError("Catalog snapshot timed out")
    check()
    with TemporaryDirectory(prefix=".catalog-snapshot-", dir=destination.parent) as staging:
        snapshot = Path(staging) / "catalog.db"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(snapshot)) as copied:
                original.backup(copied, pages=128, progress=check, sleep=0.05)
                copied.set_progress_handler(lambda: int(cancelled() or monotonic() >= deadline), 1000)
                copied.execute("PRAGMA journal_mode=DELETE")
                if copied.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                    raise ValueError("Catalog integrity check failed")
                if copied.execute("PRAGMA user_version").fetchone()[0] != 1:
                    raise ValueError("Unsupported catalog schema")
                for table, columns in (
                    ("catalog_locations", ("volume_uuid","relative_path","size","mtime_ns","ctime_ns","inode","sha256","license")),
                    ("catalog_scan_progress", ("volume_uuid","generation","status","batches")),
                ):
                    actual = tuple(row[1] for row in copied.execute(f"PRAGMA table_info({table})"))
                    if actual != columns:
                        raise ValueError("Invalid catalog schema")
                # A recovered copy must never resume an in-flight generation implicitly.
                with copied:
                    copied.execute("UPDATE catalog_scan_progress SET status='interrupted' WHERE status='running'")
        check()
        snapshot.chmod(0o600)
        with snapshot.open("rb") as handle:
            os.fsync(handle.fileno())
        with publication():
            check()
            os.link(snapshot, destination)
            directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
