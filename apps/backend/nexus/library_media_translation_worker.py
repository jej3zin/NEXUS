"""Internal one-batch fixture coordinator; no native or public runtime.

The trusted controller must supply a private dedicated DB/directory and a
runner that owns and joins its processes before returning. The callback
is not an isolation boundary or proof of qualified inference.
"""
from dataclasses import dataclass, field
import os
import stat
from time import monotonic

from . import library_media_translation as t
from . import library_media_translation_ollama as o
from . import library_media_translation_progress as p
from .library_acquisition_guardian import _check_db_directory
from .library_acquisition_handoff import _database_identity, _durable
from .library_catalog_guardian import _authorize, _cancelled
from .library_media_translation_artifacts import DIGEST
from .library_quarantine_worker import worker_lease

RUN = "library.media.translation.job.execute.fixture"
ACTIONS = (RUN, p.INSPECT, p.CHECKPOINT)
MAX_SECONDS = 180


@dataclass(frozen=True)
class Response:
    wire_sha256: str
    status: int
    envelope: bytes = field(repr=False)


def _identity(db, directory_fd):
    _check_db_directory(db, directory_fd)
    _durable(db)
    identity = _database_identity(db)
    path = next(row[2] for row in db.execute("PRAGMA database_list") if row[1] == "main")
    info = os.stat(os.path.basename(path), dir_fd=directory_fd, follow_symlinks=False)
    if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
            or (info.st_dev, info.st_ino) != identity):
        raise PermissionError("Private translation database file required")
    return identity


def guarded_execute_batch(guardian, db, directory_fd, source, *,
                          expected_revision, run_fixture, cancelled,
                          timeout_seconds=MAX_SECONDS, **inputs):
    """Run only the next exact batch, never retry or publish a sidecar.

    A single cooperative lease covers preflight, runner lifetime/cleanup and
    checkpoint. Crash before commit leaves the last committed revision.
    The deadline/STOP are cooperative until a bounded native supervisor
    is separately qualified. No callback may be supplied by an API/model.
    """
    if (type(expected_revision) is not int or expected_revision < 0
            or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= MAX_SECONDS
            or not callable(run_fixture) or not callable(cancelled)):
        raise ValueError("Invalid translation fixture execution")
    epoch = _authorize(guardian, ACTIONS)
    deadline = monotonic()+timeout_seconds

    def stop():
        return _cancelled(guardian, epoch, lambda: cancelled() or monotonic() >= deadline)

    def check():
        if stop():
            raise InterruptedError("Translation fixture execution interrupted")

    check()
    plan = p.plan(source, **inputs)
    if inputs["profile"].model_sha256_claim != DIGEST:
        raise PermissionError("Exact pinned model manifest required")
    with worker_lease(directory_fd) as owned:
        identity = _identity(db, owned)

        def recheck():
            check()
            if _identity(db, owned) != identity:
                raise PermissionError("Translation database identity changed")

        recheck()
        progress, _ = p.guarded_inspect(guardian, db, source, cancelled=stop, **inputs)
        if progress.completed != expected_revision or progress.completed == progress.total:
            raise ValueError("Exact unfinished translation revision required")
        batch = plan.batches[expected_revision]
        prepared = o.prepare(batch.source, **dict(inputs,
            expected_source_sha256=t._digest(batch.source)))
        if prepared.wire_sha256 != batch.wire_sha256:
            raise ValueError("Translation wire identity changed")
        recheck()
        # The authorization lease is intentionally not held across inference.
        response = run_fixture(prepared, stop, deadline)
        recheck()
        if (type(response) is not Response or response.wire_sha256 != prepared.wire_sha256):
            raise ValueError("Unexpected runner response identity")
        return p._checkpoint(guardian, db, source, response.envelope,
            expected_revision=expected_revision, expected_wire_sha256=prepared.wire_sha256,
            status=response.status, cancelled=stop, epoch=epoch, actions=ACTIONS, **inputs)
