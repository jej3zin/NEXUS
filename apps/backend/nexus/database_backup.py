"""Create or restore a verified Foundation SQLite snapshot to a new file."""

import argparse
from contextlib import AbstractContextManager, closing, nullcontext
from collections.abc import Callable
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import monotonic

from nexus.schema import SCHEMA_VERSION, check_current_objects, read_schema_version


def _require_new_destination(destination: Path) -> None:
    # A missing main file is insufficient: SQLite may consume an orphaned
    # journal or WAL associated with this name. Never delete those files.
    for suffix in ("", "-wal", "-shm", "-journal"):
        path = destination.with_name(destination.name + suffix)
        if os.path.lexists(path):
            raise FileExistsError(path)


def copy_database(
    source: Path,
    destination: Path,
    *,
    publication: Callable[[], AbstractContextManager] = nullcontext,
    recovery_copy: bool = False,
    independent_security: bool = False,
    cancelled: Callable[[], bool] | None = None,
) -> None:
    source = source.resolve(strict=True)
    source_uri = source.as_uri() + "?mode=ro"
    _require_new_destination(destination)

    deadline = monotonic() + 30

    def check_deadline(*_args):
        if cancelled is not None and cancelled():
            raise PermissionError("SQLite snapshot revoked")
        if monotonic() >= deadline:
            raise TimeoutError("SQLite snapshot exceeded its time limit")

    # Stage alongside the destination so publication can use an atomic hard link.
    with TemporaryDirectory(prefix=".nexus-snapshot-", dir=destination.parent) as staging:
        snapshot = Path(staging) / "snapshot.db"
        with closing(sqlite3.connect(source_uri, uri=True)) as original:
            with closing(sqlite3.connect(snapshot)) as copied:
                original.backup(copied, pages=128, progress=check_deadline, sleep=0.05)
                copied.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
                try:
                    copied.execute("PRAGMA journal_mode=DELETE")
                    if copied.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                        raise ValueError("SQLite integrity check failed")
                    version = read_schema_version(copied)
                    if (recovery_copy or independent_security) and version != SCHEMA_VERSION:
                        raise ValueError("Recovery copy requires the current Foundation schema")
                    if version == SCHEMA_VERSION:
                        check_current_objects(copied)
                    # When security lives outside release data, the embedded
                    # legacy state is non-authoritative and must never restore
                    # an active policy on a data-only copy.
                    if recovery_copy or independent_security or os.path.lexists(source.with_name(source.name + ".guardian-stop")):
                        with copied:
                            copied.execute("UPDATE guardian_state SET stopped=1 WHERE id=1")
                except sqlite3.OperationalError as error:
                    if error.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT:
                        check_deadline()
                        raise TimeoutError("SQLite snapshot verification exceeded its time limit") from error
                    raise

        check_deadline()
        snapshot.chmod(0o600)
        with snapshot.open("rb") as handle:
            os.fsync(handle.fileno())
        with publication():
            check_deadline()
            # Callers must serialize access to the trusted destination directory.
            # Recheck after acquiring the publication context, since staging may
            # have taken time. The hard link still prevents main-file overwrite.
            _require_new_destination(destination)
            os.link(snapshot, destination)
            directory = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        copy_database(args.source, args.destination)
    except (OSError, sqlite3.Error, ValueError) as error:
        parser.exit(1, f"Snapshot failed: {error}\n")


if __name__ == "__main__":
    main()
