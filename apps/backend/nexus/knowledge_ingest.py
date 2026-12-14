"""Offline, bounded ingestion preview. Untrusted data; no model or database writes."""
from dataclasses import dataclass
from hashlib import sha256
import json

MAX_BYTES = 8 * 1024 * 1024
MAX_RECORDS = 10_000
MAX_RECORD_CHARS = 12_000
SUPPORTED_KINDS = frozenset({"txt", "jsonl"})


@dataclass(frozen=True)
class Record:
    ordinal: int
    content: str
    digest: str


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError("Non-finite JSON number")


def _record(ordinal, content):
    if ordinal > MAX_RECORDS or len(content) > MAX_RECORD_CHARS:
        raise ValueError("Knowledge record limit exceeded")
    try:
        encoded = content.encode("utf-8")
    except UnicodeError as error:
        raise ValueError("Invalid Unicode in record") from error
    return Record(ordinal, content, sha256(encoded).hexdigest())


def preview(kind: str, data: bytes) -> tuple[Record, ...]:
    """Return all records or raise. No partial result, truncation or execution.

    JSONL must contain objects; metadata and source claims remain unverified.
    TXT is split into contiguous blocks, preserving decoded text exactly.
    The caller must bound file reads before constructing the bytes object.
    """
    if kind not in SUPPORTED_KINDS:
        raise ValueError("Unsupported knowledge format")
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("Knowledge file size exceeds limits or is empty")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeError as error:
        raise ValueError("Invalid UTF-8") from error
    if not text.strip() or "\x00" in text:
        raise ValueError("Empty or invalid knowledge text")

    if kind == "txt":
        return tuple(_record(i + 1, text[start:start + MAX_RECORD_CHARS])
                     for i, start in enumerate(range(0, len(text), MAX_RECORD_CHARS)))

    records = []
    for number, line in enumerate(text.split("\n"), 1):
        if not line.strip():
            continue
        if len(line) > MAX_RECORD_CHARS:
            raise ValueError(f"JSONL line {number} exceeds record limit")
        try:
            value = json.loads(line, object_pairs_hook=_unique_object,
                               parse_constant=_nonfinite)
            if not isinstance(value, dict) or not value:
                raise ValueError("Expected nonempty JSON object")
            content = json.dumps(value, ensure_ascii=False, sort_keys=True,
                                 separators=(",", ":"), allow_nan=False)
            records.append(_record(len(records) + 1, content))
        except (ValueError, RecursionError) as error:
            raise ValueError(f"Invalid JSONL record at line {number}") from error
    if not records:
        raise ValueError("No knowledge records")
    return tuple(records)
