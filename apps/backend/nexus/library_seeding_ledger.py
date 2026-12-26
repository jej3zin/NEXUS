"""Internal synthetic upload accounting; no socket, files, or upload permission."""
from dataclasses import dataclass
from . import library_seeding_queue as queue

MAX_ATTEMPTS = 128  # fixed fixture first piece = 16 KiB; aggregate <=2 MiB


@dataclass(frozen=True)
class Account:
    charged: int
    confirmed: int
    active: int
    attempts: int
    remaining: int
    active_key: str | None


def _rows(db, plan):
    queue._require_transaction(db)
    if queue._get(db, plan.intent.request_id) != plan:
        raise PermissionError("Ledger plan changed")
    rows = db.execute("""SELECT attempt_id,revision,reserved,confirmed,status
        FROM main.seeding_fixture_attempts WHERE request_id=? LIMIT ?""",
        (plan.intent.request_id, MAX_ATTEMPTS+1)).fetchall()
    if len(rows) > MAX_ATTEMPTS:
        raise RuntimeError("Ledger capacity exceeded")
    for key, revision, reserved, confirmed, status in rows:
        if (type(key) is not str or type(revision) is not int or not 0 <= revision <= plan.revision
                or type(reserved) is not int or type(confirmed) is not int
                or not 0 <= confirmed <= reserved <= plan.intent.max_upload_bytes or reserved == 0
                or status not in ("active","completed","recovered","legacy")
                or (status == "legacy" and (key != "legacy" or confirmed != 0
                    or reserved != plan.intent.max_upload_bytes))
                or (status != "legacy" and (not queue._DIGEST.fullmatch(key)
                    or reserved > plan.intent.content_bytes))
                or (status == "completed" and not confirmed == reserved == plan.intent.content_bytes)):
            raise RuntimeError("Invalid fixture ledger row")
    charged = sum(r[2] for r in rows)
    confirmed = sum(r[3] for r in rows)
    active = sum(r[4] == "active" for r in rows)
    if charged > plan.intent.max_upload_bytes or active > 1:
        raise RuntimeError("Invalid cumulative fixture account")
    return rows, Account(charged, confirmed, active, len(rows),
                         plan.intent.max_upload_bytes-charged,
                         next((r[0] for r in rows if r[4] == "active"),None))


def account(db, plan):
    return _rows(db, plan)[1]


def admit(db, plan, key):
    rows, total = _rows(db, plan)
    if (not queue._DIGEST.fullmatch(key) or total.active or total.attempts >= MAX_ATTEMPTS
            or total.remaining < plan.intent.content_bytes or any(r[0] == key for r in rows)):
        raise PermissionError("Fixture allocation blocked or cumulative quota exhausted")


def reserve(db, plan, key, offset, amount):
    """Commit this separately BEFORE any bytes in the piece can be transmitted."""
    rows, total = _rows(db, plan)
    if (type(offset) is not int or type(amount) is not int or amount <= 0
            or offset < 0 or offset + amount > plan.intent.content_bytes
            or amount > total.remaining):
        raise PermissionError("Invalid or exhausted fixture reservation")
    if offset == 0:
        admit(db, plan, key)
        db.execute("""INSERT INTO main.seeding_fixture_attempts VALUES(?,?,?,?,0,'active')""",
                   (plan.intent.request_id,key,plan.revision,amount))
    else:
        row = next((r for r in rows if r[0] == key), None)
        if row != (key,plan.revision,offset,offset,"active"):
            raise PermissionError("Previous fixture piece not confirmed")
        db.execute("""UPDATE main.seeding_fixture_attempts SET reserved=reserved+?
            WHERE request_id=? AND attempt_id=?""", (amount,plan.intent.request_id,key))


def check_write(db, plan, key, offset, amount):
    rows, _ = _rows(db, plan)
    row = next((r for r in rows if r[0] == key), None)
    if (row is None or row[1] != plan.revision or row[4] != "active"
            or row[3] != offset or not 0 < amount <= row[2]-offset):
        raise PermissionError("Missing durable fixture reservation")


def record(db, plan, key, offset, count):
    check_write(db,plan,key,offset,count)
    db.execute("""UPDATE main.seeding_fixture_attempts SET confirmed=confirmed+?
        WHERE request_id=? AND attempt_id=?""", (count,plan.intent.request_id,key))


def finish(db, plan, key):
    rows, _ = _rows(db, plan)
    expected = plan.intent.content_bytes
    if (key,plan.revision,expected,expected,"active") not in rows:
        raise PermissionError("Incomplete durable fixture progress")
    db.execute("""UPDATE main.seeding_fixture_attempts SET status='completed'
        WHERE request_id=? AND attempt_id=?""", (plan.intent.request_id,key))


def recover(db, plan, key):
    """Close an exact abandoned attempt; never refund uncertain reservations."""
    rows, _ = _rows(db, plan)
    if not any(r[0] == key and r[4] == "active" for r in rows):
        raise PermissionError("No matching abandoned fixture attempt")
    db.execute("""UPDATE main.seeding_fixture_attempts SET status='recovered'
        WHERE request_id=? AND attempt_id=?""", (plan.intent.request_id,key))
    return account(db,plan)
