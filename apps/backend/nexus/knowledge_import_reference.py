"""Bounded presentation of structured imports; all reported fields are unverified."""
from datetime import date
import json
import re
from urllib.parse import urlsplit

SOURCE = re.compile(r"knowledge-import:v1:(?:(?:json|jsonl|sqlite):[0-9a-f]{64}|jsonl:[0-9a-f]{64}:p[0-9]{2})\Z")


def _date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
        return None
    try:
        return date.fromisoformat(value + {4: "-01-01", 7: "-01", 10: ""}[len(value)])
    except ValueError:
        return None


def _event(value, precision):
    if not isinstance(value, str):
        return None
    if precision == "interval":
        parts = value.split("/")
        if len(parts) == 2:
            a, b = map(_date, parts)
            if a is not None and b is not None and a <= b:
                return value
    elif isinstance(precision, str) and len(value) == {"year": 4, "month": 7, "day": 10}.get(precision) and _date(value):
        return value
    return None


def _source_urls(value):
    if not isinstance(value, list):
        return []
    result = []
    for url in value[:8]:
        if not isinstance(url, str) or len(url) > 300 or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
            continue
        try:
            parsed = urlsplit(url)
            if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username is not None or parsed.password is not None:
                continue
            if url not in result:
                result.append(url)
        except ValueError:
            continue
        if len(result) == 4:
            break
    return result


def reference(content, source):
    """Return (reference text, reported metadata) for the versioned import schema.

    Unknown shapes stay in the existing generic retrieval path. No network I/O.
    Dates and URLs are claims, not evidence of factual accuracy or freshness.
    """
    if not isinstance(source, str) or not SOURCE.fullmatch(source) or not isinstance(content, str) or len(content) > 12000:
        return None
    try:
        obj = json.loads(content)
    except (ValueError, RecursionError):
        return None
    if not isinstance(obj, dict) or obj.get("schema_version") != "1.0":
        return None
    title, text = obj.get("title"), obj.get("text")
    if not isinstance(title, str) or not title.strip() or not isinstance(text, str) or not text.strip():
        return None
    metadata = {"import_schema": "1.0", "source_claims_verified": False}
    precision = obj.get("date_precision")
    event = _event(obj.get("event_date"), precision)
    if event is not None:
        metadata.update(reported_event_date=event, reported_date_precision=precision)
    urls = _source_urls(obj.get("source_urls"))
    if urls:
        metadata["reported_source_urls"] = urls
    status = obj.get("status")
    if isinstance(status, str) and status in {"histórico", "em_evolução", "provisório", "revisável"}:
        metadata["reported_status"] = status
    record_id = obj.get("id")
    if isinstance(record_id, str) and re.fullmatch(r"[A-Za-z0-9._-]{1,100}", record_id):
        metadata["reported_record_id"] = record_id
    return title + ("\nData do evento informada: " + event if event else "") + "\n" + text, metadata
