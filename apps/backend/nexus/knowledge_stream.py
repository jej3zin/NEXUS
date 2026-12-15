"""Validate a full TXT/JSONL stream, retaining only one bounded review page."""
import codecs
from hashlib import sha256
from hmac import compare_digest
import json
import re
from time import monotonic

from nexus.knowledge_ingest import MAX_RECORD_CHARS, MAX_RECORDS, _record, _load_object, _encode_object

MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_CANONICAL_BYTES = 64 * 1024 * 1024
READ_BYTES = 64 * 1024
PAGE_RECORDS = 100
TIMEOUT = 15.0
KINDS = frozenset({"txt", "jsonl"})


def scan_page(kind, stream, size, file_digest, *, page=0, cancelled=lambda: False):
    """Read from offset zero. Never publish a partial or unverified file preview.

    Fixed page boundaries preserve record order and original file provenance.
    A full pass on each request deliberately avoids retaining an untrusted index.
    No persistent writes, source registration or authorization occur here.
    """
    if (kind not in KINDS or type(size) is not int or not 1 <= size <= MAX_FILE_BYTES
            or not isinstance(file_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", file_digest)
            or type(page) is not int or not 0 <= page < (MAX_RECORDS + PAGE_RECORDS - 1)//PAGE_RECORDS):
        raise ValueError("Invalid stream declaration")
    deadline = monotonic() + TIMEOUT
    digest = sha256()
    decoder = codecs.getincrementaldecoder("utf-8-sig")("strict")
    pending = ""
    consumed = count = canonical_bytes = 0
    selected = []
    start = page * PAGE_RECORDS

    def check():
        if cancelled():
            raise InterruptedError("Knowledge stream cancelled")
        if monotonic() >= deadline:
            raise TimeoutError("Knowledge stream deadline")

    def emit(content):
        nonlocal count, canonical_bytes
        check()
        if not content.strip():
            raise ValueError("Blank knowledge record")
        count += 1
        record = _record(count, content)
        canonical_bytes += len(content.encode("utf-8"))
        if canonical_bytes > MAX_CANONICAL_BYTES:
            raise ValueError("Canonical knowledge exceeds quota")
        if start < count <= start + PAGE_RECORDS:
            selected.append({"ordinal": record.ordinal, "content": record.content, "digest": record.digest})

    def line(value):
        if len(value) > MAX_RECORD_CHARS:
            raise ValueError("JSONL line exceeds record limit")
        if not value.strip():
            return
        try:
            emit(_encode_object(_load_object(value)))
        except RecursionError as error:
            raise ValueError("JSONL nesting exceeds limit") from error

    def feed(text):
        nonlocal pending
        if "\x00" in text:
            raise ValueError("Invalid knowledge text")
        pending += text
        if kind == "txt":
            complete = len(pending)//MAX_RECORD_CHARS * MAX_RECORD_CHARS
            for offset in range(0, complete, MAX_RECORD_CHARS):
                emit(pending[offset:offset+MAX_RECORD_CHARS])
            pending = pending[complete:]
        else:
            parts = pending.split("\n")
            for value in parts[:-1]:
                line(value)
            pending = parts[-1]
            if len(pending) > MAX_RECORD_CHARS:
                raise ValueError("JSONL line exceeds record limit")

    try:
        while consumed < size:
            check()
            amount = min(READ_BYTES, size-consumed)
            data = stream.read(amount)
            if not isinstance(data, bytes) or not data or len(data)>amount:
                raise ValueError("Invalid or truncated knowledge stream")
            consumed += len(data)
            digest.update(data)
            feed(decoder.decode(data))
        check()
        if stream.read(1) != b"":
            raise ValueError("Knowledge stream exceeds declared size")
        feed(decoder.decode(b"", final=True))
    except UnicodeError as error:
        raise ValueError("Invalid UTF-8 knowledge stream") from error
    if pending:
        if kind == "txt":
            emit(pending)
        else:
            line(pending)
    check()
    if not compare_digest(digest.hexdigest(), file_digest):
        raise ValueError("Knowledge stream digest mismatch")
    if not selected:
        raise ValueError("Empty knowledge or page outside stream")
    payload = {"version": 1, "kind": kind, "file_digest": file_digest, "page": page,
               "records": [[item["ordinal"], item["digest"]] for item in selected]}
    batch_digest = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {"kind": kind, "file_digest": file_digest, "digest": batch_digest, "page": page,
            "count": len(selected), "total_records": count, "page_records": PAGE_RECORDS,
            "next_page": page+1 if count > start+PAGE_RECORDS else None, "records": selected}
