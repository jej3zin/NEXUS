"""Read-only timeline projection of independent maintenance reports."""
from datetime import datetime, timedelta, timezone

from nexus.selfdev_startup_summary import project_reports


def startup_timeline(reports, *, now=None):
    """Return an explicit availability flag and bounded seven-day results."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Timezone required')
    if reports is None:
        return {'available': False, 'reports': []}, []
    try:
        rows = project_reports(reports)
    except (ValueError, TypeError, KeyError, OverflowError):
        return {'available': False, 'reports': []}, []
    rows = [row for row in rows if now - timedelta(days=7) <= datetime.fromisoformat(row['ended']) <= now]
    rows.sort(key=lambda row: (datetime.fromisoformat(row['ended']), row['session']), reverse=True)
    events = [{'id': 'selfdev:' + row['session'], 'timestamp': row['ended'],
               'category': 'selfdev', 'action': row['state'], 'source': row['revision']}
              for row in rows]
    return {'available': True, 'reports': rows}, events


def combine_events(events, startup, limit):
    """Merge authoritative events without introducing duplicates or exceeding the limit."""
    if type(limit) is not int or not 1 <= limit <= 500:
        raise ValueError('Invalid timeline limit')
    unique = {row['id']: row for row in events}
    for row in startup:
        unique.setdefault(row['id'], row)
    return sorted(unique.values(), key=lambda row: (datetime.fromisoformat(row['timestamp']), row['id']), reverse=True)[:limit]
