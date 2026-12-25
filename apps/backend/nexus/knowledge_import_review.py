"""Offline review of structured imports, not a factual verification or mutation."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from time import monotonic

from nexus.knowledge_import_reference import reference
from nexus.knowledge_review import review_hint

MAX_RECORDS = 2000
TIMEOUT = 2.0
ACTIONS = ("learning.read", "memory.read")


class SnapshotLimitError(ValueError):
    """A complete snapshot exceeds the configured quota."""


def audit(store, *, limit=25, now=None):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValueError("Invalid review limit")
    now = now if now is not None else datetime.now(timezone.utc)
    deadline = monotonic() + TIMEOUT
    counts = Counter()
    groups = {}
    priorities = []
    with closing(store.connect()) as db:
        db.execute("PRAGMA busy_timeout=100")
        db.execute("PRAGMA query_only=ON")
        db.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
        db.execute("BEGIN")
        rows = db.execute(
            "SELECT p.id,p.content,p.source,p.reviewed_at FROM learning_proposals p "
            "JOIN memories m ON m.id=p.id AND m.source='learning:'||p.id AND m.content=p.content "
            "LEFT JOIN memory_metadata a ON a.memory_id=m.id "
            "WHERE p.kind='knowledge' AND p.state='approved' "
            "AND coalesce(a.layer,'unclassified')!='archived' "
            "AND p.source GLOB 'knowledge-import:v1:*' ORDER BY p.id LIMIT ?", (MAX_RECORDS + 1,))
        for ident, content, source, reviewed_at in rows:
            if monotonic() >= deadline:
                raise TimeoutError("Import review timed out")
            counts["scanned"] += 1
            if counts["scanned"] > MAX_RECORDS:
                raise SnapshotLimitError("Import review exceeds snapshot limit")
            parsed = reference(content, source)
            if parsed is None:
                counts["generic"] += 1
                continue
            text, meta = parsed
            counts["structured"] += 1
            hint = review_hint(reviewed_at, now=now)
            status = meta.get("reported_status")
            interval = 7 if status in {"provisório", "em_evolução"} else 30
            age = hint["review_age_days"]
            reasons = []
            if age is None:
                reasons.append("unknown_review_date")
            elif age >= interval:
                reasons.append("review_due")
            for field, reason in (("reported_source_urls", "missing_reported_source"),
                                  ("reported_event_date", "missing_reported_event_date"),
                                  ("reported_status", "unknown_reported_status")):
                if field not in meta:
                    reasons.append(reason)
            counts.update(reasons)
            item = {"id": ident, "source": source, "review_age_days": age,
                    "review_interval_days": interval, "reported_status": status, "reasons": reasons}
            if reasons:
                priorities.append(item)
            record_id = meta.get("reported_record_id")
            if record_id:
                # Only compare the projected title, date and text. Source-only
                # changes are not contradictory factual claims.
                digest = sha256(text.encode("utf-8")).hexdigest()
                variants = groups.setdefault(record_id, {})
                variants.setdefault(digest, []).append(ident)
        if monotonic() >= deadline:
            raise TimeoutError("Import review timed out")
    variants = []
    for record_id, values in sorted(groups.items()):
        if len(values) > 1:
            ids = sorted(ident for members in values.values() for ident in members)
            variants.append({"reported_record_id": record_id, "distinct_projections": len(values),
                             "record_count": len(ids), "record_ids": ids[:8],
                             "status": "compare_manually"})
    priorities.sort(key=lambda item: (-len(item["reasons"]),
                                      -(item["review_age_days"] if item["review_age_days"] is not None else 10**9),
                                      item["id"]))
    return {"scanned": counts["scanned"], "structured": counts["structured"], "generic": counts["generic"],
            "reason_counts": {key: counts[key] for key in ("unknown_review_date", "review_due",
                              "missing_reported_source", "missing_reported_event_date", "unknown_reported_status")},
            "priority_count": len(priorities), "priorities": priorities[:limit],
            "variant_group_count": len(variants), "variant_groups": variants[:limit],
            "snapshot_limit": MAX_RECORDS, "network_used": False, "verified": False,
            "requires_human_review": True}
