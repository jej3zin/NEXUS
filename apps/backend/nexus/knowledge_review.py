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
