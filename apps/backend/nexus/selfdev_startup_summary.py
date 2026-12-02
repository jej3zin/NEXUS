"""Minimal public startup results, never raw logs or maintenance credentials."""
from datetime import datetime, timezone
import json
import re

from nexus.selfdev_startup import CHECKS, OUTCOMES, TERMINAL, _session
from nexus.selfdev_diagnostics import validate_diagnostics
from nexus.selfdev_environment import validate_environment

LIMIT = 20
MAX_BYTES = 32 * 1024


def _date(value):
    if not isinstance(value, str) or len(value) > 40:
        raise ValueError('Invalid report date')
    date = datetime.fromisoformat(value)
    if date.tzinfo is None:
        raise ValueError('Timezone required')
    return date.astimezone(timezone.utc)


def project_reports(records):
    """Allowlist fields; validate both before sending and after receipt."""
    if not isinstance(records, list) or len(records) > LIMIT:
        raise ValueError('Invalid result count')
    results, seen = [], set()
    for row in records:
        session = _session(row['session'])
        revision, state, checks = row['revision'], row['state'], row['checks']
        if (session in seen or not isinstance(revision, str)
                or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', revision)
                or state not in TERMINAL or not isinstance(checks, dict)
                or any(k not in CHECKS or v not in OUTCOMES for k, v in checks.items())):
            raise ValueError('Invalid result metadata')
        failed = 'failed' in checks.values()
        passed = all(checks.get(k) == 'passed' for k in CHECKS)
        if failed != (state == 'failed') or (state == 'passed' and not passed) or (state == 'incomplete' and passed):
            raise ValueError('Inconsistent result state')
        started, ended = _date(row['started']), _date(row['ended'])
        if ended < started:
            raise ValueError('Invalid report chronology')
        seen.add(session)
        results.append(dict(session=session, revision=revision, state=state,
                            started=started.isoformat(), ended=ended.isoformat(),
                            checks=dict(checks)))
        if "environment" in row:
            results[-1]["environment"] = validate_environment(row["environment"])
        if "diagnostics" in row:
            results[-1]["diagnostics"] = validate_diagnostics(row["diagnostics"], checks)
    return results


def encode_reports(records):
    payload = json.dumps(project_reports(records), separators=(',', ':'), ensure_ascii=True).encode('ascii')
    if len(payload) > MAX_BYTES:
        raise ValueError('Oversized report')
    return payload


def decode_reports(payload):
    if not 0 < len(payload) <= MAX_BYTES:
        raise ValueError('Invalid report size')
    return project_reports(json.loads(payload))
