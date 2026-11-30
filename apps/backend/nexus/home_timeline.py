"""Read-only, bounded timeline from authoritative local records."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3
from fastapi import APIRouter, Query, Request
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/home")

# Fixed statements; never return memory contents, proposal bodies or credentials.
QUERIES = (
    ("memory", "SELECT id, created_at, 'created', source FROM memories WHERE created_at>=? ORDER BY created_at DESC LIMIT ?"),
    ("learning", "SELECT id, created_at, 'proposed', source FROM learning_proposals WHERE created_at>=? ORDER BY created_at DESC LIMIT ?"),
    ("learning-review", "SELECT id, reviewed_at, state, 'review' FROM learning_proposals WHERE reviewed_at>=? ORDER BY reviewed_at DESC LIMIT ?"),
    ("project", "SELECT id, timestamp, action, 'project' FROM strategic_events WHERE timestamp>=? ORDER BY timestamp DESC LIMIT ?"),
    ("skill", "SELECT id, timestamp, action, 'skill' FROM skill_events WHERE timestamp>=? ORDER BY timestamp DESC LIMIT ?"),
    ("research", "SELECT id, created_at, 'captured', 'research' FROM research_evidence WHERE created_at>=? ORDER BY created_at DESC LIMIT ?"),
    ("guardian", "SELECT id, timestamp, action || ':' || decision, 'guardian' FROM guardian_audit WHERE timestamp>=? AND (action IN ('guardian.stop','guardian.resume','memory.write','memory.delete','learning.review','voice.capture','screen.capture','folder.select') OR decision!='allow') ORDER BY timestamp DESC LIMIT ?"),
)


def recent_events(path, limit=200, now=None):
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=7)).isoformat()
    rows = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        for category, sql in QUERIES:
            for identifier, timestamp, action, source in db.execute(sql, (cutoff, limit)):
                try:
                    date = datetime.fromisoformat(timestamp)
                    if date.tzinfo is None or not now-timedelta(days=7) <= date <= now:
                        continue
                except (TypeError, ValueError):
                    continue
                rows.append({"id": f"{category}:{identifier}", "timestamp": date.isoformat(),
                             "category": category, "action": str(action)[:120],
                             "source": str(source)[:120]})
    rows.sort(key=lambda item: item["timestamp"], reverse=True)
    return rows[:limit]


@router.get("/timeline")
def timeline(request: Request, limit: int = Query(200, ge=1, le=500)):
    authorize(request, "guardian.read")
    return {"days": 7, "events": recent_events(request.app.state.db, limit)}
