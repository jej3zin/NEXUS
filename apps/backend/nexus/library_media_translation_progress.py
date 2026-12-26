"""Dormant bounded translation checkpoint ledger; no runner or publication.

The controller owns a private SQLite database and supplies the original source
and exact request inputs on every operation. Stored envelopes are untrusted
review material, not evidence of actual model execution.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field

from . import library_media_subtitles as s
from . import library_media_translation as t
from . import library_media_translation_ollama as o
from .library_catalog_guardian import _authorize

CREATE = "library.media.translation.job.create"
CHECKPOINT = "library.media.translation.job.checkpoint"
INSPECT = "library.media.translation.job.inspect"
MAX_JOBS = 16
POLICY = "library-translation-checkpoint-v1"


@dataclass(frozen=True)
class Batch:
    first: int
    count: int
    source: bytes = field(repr=False)
    wire_sha256: str


@dataclass(frozen=True)
class Plan:
    identity: str
    batches: tuple[Batch, ...]


@dataclass(frozen=True)
class Progress:
    identity: str
    completed: int
    total: int
    review_required: bool = True
    production_qualified: bool = False


@dataclass(frozen=True)
class Review:
    derivative: s.Derivative
    cues: tuple[t.ReviewCue, ...] = field(repr=False)
    identity: str


def plan(source, **inputs):
    """Greedy deterministic contiguous batches within existing wire limits."""
    request = t.prepare_request(source, **inputs)
    cues = s.parse_srt(source)
    batches = []
    offset = 0
    while offset < len(cues):
        for count in range(min(o.MAX_CUES, len(cues)-offset), 0, -1):
            subset = s.render_srt(tuple(s.Cue(i, c.start_ms, c.end_ms, c.text)
                for i, c in enumerate(cues[offset:offset+count], 1)))
            try:
                wire = o.prepare(subset, **dict(inputs,
                    expected_source_sha256=t._digest(subset)))
            except ValueError:
                if count == 1:
                    raise
                continue
            batches.append(Batch(offset+1, count, subset, wire.wire_sha256))
            offset += count
            break
    identity = t._digest(t._json([POLICY, request.request_sha256,
        [[b.first, b.count, b.wire_sha256] for b in batches]]))
    return Plan(identity, tuple(batches))


@contextmanager
def _transaction(db):
    if db.in_transaction:
        raise RuntimeError("Expected dedicated idle translation connection")
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(db):
    with _transaction(db):
        db.execute("""CREATE TABLE IF NOT EXISTS media_translation_jobs (
            identity TEXT PRIMARY KEY, total INTEGER NOT NULL
                CHECK(total BETWEEN 1 AND 24),
            completed INTEGER NOT NULL DEFAULT 0
                CHECK(completed BETWEEN 0 AND total)
        ) WITHOUT ROWID""")
        db.execute("""CREATE TABLE IF NOT EXISTS media_translation_checkpoints (
            identity TEXT NOT NULL, ordinal INTEGER NOT NULL
                CHECK(ordinal BETWEEN 0 AND 23),
            envelope_sha256 TEXT NOT NULL, envelope BLOB NOT NULL
                CHECK(length(envelope) BETWEEN 1 AND 131072),
            PRIMARY KEY(identity, ordinal)
        ) WITHOUT ROWID""")


def _stop(cancelled):
    if cancelled():
        raise InterruptedError("Translation checkpoint cancelled")


def _accepted(batch, raw, inputs):
    return o.accept(batch.source, raw, expected_wire_sha256=batch.wire_sha256,
        status=200, **dict(inputs, expected_source_sha256=t._digest(batch.source)))


def _load(db, p, inputs, cancelled):
    row = db.execute("SELECT total,completed FROM media_translation_jobs WHERE identity=?",
                     (p.identity,)).fetchone()
    if (row is None or row[0] != len(p.batches) or type(row[1]) is not int
            or not 0 <= row[1] <= row[0]):
        raise ValueError("Unknown or invalid exact translation job")
    metadata = db.execute("""SELECT ordinal,envelope_sha256,length(envelope)
        FROM media_translation_checkpoints WHERE identity=? ORDER BY ordinal LIMIT 25""",
        (p.identity,)).fetchall()
    if len(metadata) != row[1]:
        raise ValueError("Invalid checkpoint coverage")
    accepted = []
    for i, (ordinal, digest, size) in enumerate(metadata):
        _stop(cancelled)
        if ordinal != i or type(size) is not int or not 1 <= size <= o.MAX_ENVELOPE:
            raise ValueError("Invalid checkpoint sequence or size")
        raw = db.execute("""SELECT envelope FROM media_translation_checkpoints
            WHERE identity=? AND ordinal=?""", (p.identity, i)).fetchone()[0]
        if type(raw) is not bytes or t._digest(raw) != t._hash(digest):
            raise ValueError("Checkpoint integrity mismatch")
        accepted.append(_accepted(p.batches[i], raw, inputs))
    return Progress(p.identity, row[1], row[0]), accepted


def guarded_create(guardian, db, source, *, cancelled, **inputs):
    epoch = _authorize(guardian, (CREATE,))
    _stop(cancelled)
    p = plan(source, **inputs)
    with guardian.authorized_publication(epoch, (CREATE,)), _transaction(db):
        _stop(cancelled)
        if db.execute("SELECT count(*) FROM media_translation_jobs").fetchone()[0] >= MAX_JOBS:
            raise ValueError("Experimental translation ledger capacity reached")
        db.execute("INSERT INTO media_translation_jobs(identity,total) VALUES (?,?)",
                   (p.identity, len(p.batches)))
        _stop(cancelled)
    return Progress(p.identity, 0, len(p.batches))


def guarded_checkpoint(guardian, db, source, raw, *, expected_revision,
                       expected_wire_sha256, status, cancelled, **inputs):
    """Commit one complete response at the next ordinal, never launch a model."""
    epoch = _authorize(guardian, (CHECKPOINT,))
    return _checkpoint(guardian, db, source, raw, expected_revision=expected_revision,
        expected_wire_sha256=expected_wire_sha256, status=status, cancelled=cancelled,
        epoch=epoch, actions=(CHECKPOINT,), **inputs)


def _checkpoint(guardian, db, source, raw, *, expected_revision,
                expected_wire_sha256, status, cancelled, epoch, actions, **inputs):
    """Trusted internal checkpoint under the original operation epoch."""
    _stop(cancelled)
    p = plan(source, **inputs)
    if (type(expected_revision) is not int or not 0 <= expected_revision < len(p.batches)
            or type(status) is not int or status != 200
            or expected_wire_sha256 != p.batches[expected_revision].wire_sha256):
        raise ValueError("Unexpected checkpoint revision or request identity")
    candidate = _accepted(p.batches[expected_revision], raw, inputs)
    with guardian.authorized_publication(epoch, actions), _transaction(db):
        progress, _ = _load(db, p, inputs, cancelled)
        if progress.completed != expected_revision:
            raise ValueError("Stale translation checkpoint")
        db.execute("INSERT INTO media_translation_checkpoints VALUES (?,?,?,?)",
            (p.identity, expected_revision, candidate.envelope_sha256, raw))
        changed = db.execute("""UPDATE media_translation_jobs SET completed=completed+1
            WHERE identity=? AND completed=?""", (p.identity, expected_revision))
        if changed.rowcount != 1:
            raise ValueError("Stale translation job")
        _stop(cancelled)
    return Progress(p.identity, expected_revision+1, len(p.batches))


def guarded_inspect(guardian, db, source, *, cancelled, **inputs):
    epoch = _authorize(guardian, (INSPECT,))
    _stop(cancelled)
    p = plan(source, **inputs)
    with guardian.authorized_publication(epoch, (INSPECT,)), _transaction(db):
        progress, accepted = _load(db, p, inputs, cancelled)
        review = None
        if progress.completed == progress.total:
            proposals, cues = [], []
            for batch, result in zip(p.batches, accepted, strict=True):
                for item in result.candidate.review:
                    index = batch.first + item.index - 1
                    proposals.append(s.Translation(index, item.translated_text))
                    cues.append(t.ReviewCue(index, item.start_ms, item.end_ms,
                        item.original_text, item.translated_text, item.flags))
            derivative = s.derive_ptbr(source, tuple(proposals),
                source_language_claim=inputs["source_language_claim"])
            identity = t._digest(t._json(["library-translation-review-v1", p.identity,
                [item.envelope_sha256 for item in accepted], derivative.output_sha256]))
            review = Review(derivative, tuple(cues), identity)
        _stop(cancelled)
    return progress, review
