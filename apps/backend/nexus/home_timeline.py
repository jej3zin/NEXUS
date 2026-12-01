"""Read-only, bounded timeline from authoritative local records."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
import sqlite3
from fastapi import APIRouter, HTTPException, Query, Request
from nexus.guardian import Decision
from nexus.intelligence import authorize

router = APIRouter(prefix="/api/v1/home")

# Fixed statements; never return memory contents, proposal bodies or credentials.
QUERIES = (
    ("memory", "SELECT id, created_at, 'created', source, NULL FROM memories WHERE julianday(created_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(created_at) DESC LIMIT ?"),
    ("learning", "SELECT id, created_at, 'proposed', source, id FROM learning_proposals WHERE julianday(created_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(created_at) DESC LIMIT ?"),
    ("learning-review", "SELECT id, reviewed_at, state, 'review', id FROM learning_proposals WHERE julianday(reviewed_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(reviewed_at) DESC LIMIT ?"),
    ("project", "SELECT id, timestamp, action, 'project', project_id FROM strategic_events WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(timestamp) DESC LIMIT ?"),
    ("skill", "SELECT id, timestamp, action, 'skill', slug || ':' || version FROM skill_events WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(timestamp) DESC LIMIT ?"),
    ("research", "SELECT id, created_at, 'captured', 'research', NULL FROM research_evidence WHERE julianday(created_at) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(created_at) DESC LIMIT ?"),
    ("guardian", "SELECT id, timestamp, action || ':' || decision, 'guardian', NULL FROM guardian_audit WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) AND (action IN ('guardian.stop','guardian.resume','memory.write','memory.delete','learning.review','voice.capture','voice.speak','screen.capture','folder.select') OR decision!='allow') ORDER BY julianday(timestamp) DESC LIMIT ?"),
)

TASK_QUERY = ("task", "SELECT id, timestamp, state, agent, task_id FROM agent_execution_events WHERE julianday(timestamp) BETWEEN julianday(?) AND julianday(?) ORDER BY julianday(timestamp) DESC, id DESC LIMIT ?")


def recent_events(path, limit=200, now=None, *, since=None, include_tasks=False):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("Timeline requires timezone-aware time")
    now = now.astimezone(timezone.utc)
    limit = max(1, min(limit, 500))
    lower = now - timedelta(days=7) if since is None else max(now - timedelta(days=8), since)
    cutoff = lower.isoformat()
    rows = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
        db.execute("PRAGMA query_only=ON")
        for category, sql in (*QUERIES, TASK_QUERY) if include_tasks else QUERIES:
            for identifier, timestamp, action, source, subject in db.execute(sql, (cutoff, now.isoformat(), limit)):
                try:
                    date = datetime.fromisoformat(timestamp)
                    if date.tzinfo is None or not lower <= date <= now:
                        continue
                except (TypeError, ValueError):
                    continue
                group_category = "learning" if category == "learning-review" else category
                group = f"{group_category}:{subject}" if subject else None
                rows.append({"id": f"{category}:{identifier}", "timestamp": date.astimezone(timezone.utc).isoformat(),
                             "category": category, "action": str(action)[:120],
                             "source": str(source)[:120], "group": group})
    rows.sort(key=lambda item: item["timestamp"], reverse=True)
    return rows[:limit]


@router.get("/timeline")
def timeline(request: Request, limit: int = Query(200, ge=1, le=500), since: datetime | None = None):
    authorize(request, "guardian.read")
    try:
        if since is not None and since.tzinfo is None:
            raise HTTPException(422, "Timeline start requires a time zone")
        guardian = request.app.state.core.guardian
        include_tasks = not guardian.status()["stopped"] and guardian.policy.evaluate("agents.read") == Decision.ALLOW
        return {"days": 7, "events": recent_events(
            request.app.state.db, limit, since=since, include_tasks=include_tasks)}
    except (sqlite3.Error, OSError):
        raise HTTPException(503, "Local timeline unavailable")
