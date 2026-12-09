"""Read-only knowledge review hints; dates and source overlap are not truth verdicts."""
from datetime import datetime, timezone
import re

REVIEW_INTERVAL_DAYS = 30
RELEASE_REPOSITORY = re.compile(
    r"https://api\.github\.com/repos/(ollama/ollama|ggml-org/llama\.cpp)/releases/[1-9][0-9]{0,18}\Z"
)


def review_hint(reviewed_at, *, now=None):
    now = now if now is not None else datetime.now(timezone.utc)
    try:
        reviewed = datetime.fromisoformat(reviewed_at)
        if reviewed.tzinfo is None or reviewed > now:
            raise ValueError("Unreliable review timestamp")
        days = (now - reviewed).days
    except (TypeError, ValueError, OverflowError):
        return {"review_age_days": None, "review_status": "unknown"}
    return {"review_age_days": days,
            "review_status": "review_due" if days >= REVIEW_INTERVAL_DAYS else "recently_reviewed"}


def release_family(source):
    match = RELEASE_REPOSITORY.fullmatch(source or "")
    return match.group(1) if match else None


def source_overlap(items):
    """Flag different release records from one upstream, not semantic contradictions."""
    families = {}
    for item in items:
        family = release_family(item["source"])
        if family:
            families.setdefault(family, set()).add(item["source"])
    return sorted(family for family, sources in families.items() if len(sources) > 1)


def release_conflicts(items):
    """Detect incompatible reported metadata for the SAME release identifier.

    Distinct release IDs are normal evolution, not contradictions. Reports
    identify records for review, never decide which assertion is true.
    """
    grouped = {}
    for item in items:
        source = item["source"]
        if not release_family(source):
            continue
        metadata = item.get("reported_metadata", {})
        if not isinstance(metadata, dict):
            continue
        fields = grouped.setdefault(source, {})
        for field in ("version", "published_at"):
            value = metadata.get(field)
            if not isinstance(value, str):
                continue
            if field == "version":
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}", value):
                    continue
            else:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", value):
                    continue
                try:
                    datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError:
                    continue
            fields.setdefault(field, {}).setdefault(value, set()).add(item["id"])
    reports = []
    for source, fields in sorted(grouped.items()):
        for field, values in sorted(fields.items()):
            if len(values) >= 2:
                reports.append({"source": source, "field": field,
                                "values": [{"value": value, "record_ids": sorted(ids)}
                                           for value, ids in sorted(values.items())],
                                "status": "review_required"})
    return reports
