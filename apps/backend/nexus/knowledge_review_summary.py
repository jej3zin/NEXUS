"""Keep scheduled import reviews aggregate-only and independent of report details."""
import sqlite3


def summarize(store):
    from nexus.knowledge_import_review import audit, SnapshotLimitError
    try:
        report = audit(store, limit=1)
    except SnapshotLimitError:
        return {"status": "limit_exceeded"}
    except (sqlite3.Error, OSError, ValueError, TimeoutError):
        return {"status": "unavailable"}
    return {"status": "ok", **{key: report[key] for key in
            ("scanned", "structured", "generic", "priority_count", "variant_group_count", "snapshot_limit")},
            "reason_counts": dict(report["reason_counts"])}
