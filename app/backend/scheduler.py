"""Persistent local scheduler. Jobs emit notifications; they never execute shell commands."""
import json
import sqlite3
import shutil
import subprocess
import logging
import threading
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from maintenance import collect_maintenance_report

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "data" / "database" / "nexus.db"
POLL_SECONDS = 15
_stop = threading.Event()
_thread = None


def _now():
    return datetime.now(timezone.utc)


def _parse(value):
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("scheduled_at precisa incluir fuso horário")
    return parsed.astimezone(timezone.utc)


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init_scheduler():
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS scheduled_jobs(
            id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            job_type TEXT NOT NULL, recurrence TEXT NOT NULL DEFAULT 'once',
            next_run_at TEXT NOT NULL, timezone_name TEXT NOT NULL DEFAULT 'UTC',
            enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL,
            priority INTEGER NOT NULL DEFAULT 3, manual_order INTEGER NOT NULL DEFAULT 0, project_id TEXT,
            last_run_at TEXT, run_count INTEGER NOT NULL DEFAULT 0,
            paused INTEGER NOT NULL DEFAULT 0, desktop_notification INTEGER NOT NULL DEFAULT 1
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS notifications(
            id TEXT PRIMARY KEY, job_id TEXT, title TEXT NOT NULL,
            message TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL,
            read_at TEXT, severity TEXT NOT NULL DEFAULT 'info'
        )""")
        columns = {row[1] for row in db.execute("PRAGMA table_info(scheduled_jobs)")}
        for name, definition in (("priority", "INTEGER NOT NULL DEFAULT 3"), ("manual_order", "INTEGER NOT NULL DEFAULT 0"), ("project_id", "TEXT"), ("paused", "INTEGER NOT NULL DEFAULT 0"), ("desktop_notification", "INTEGER NOT NULL DEFAULT 1")):
            if name not in columns:
                db.execute(f"ALTER TABLE scheduled_jobs ADD COLUMN {name} {definition}")
        db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_due ON scheduled_jobs(enabled, next_run_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_jobs_priority ON scheduled_jobs(enabled, priority, manual_order)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications(read_at, created_at DESC)")


def create_job(title, description, scheduled_at, recurrence="once", job_type="reminder", timezone_name="UTC", priority=3, manual_order=0, project_id=None, desktop_notification=True):
    title = str(title).strip()
    if not title or len(title) > 160:
        raise ValueError("Título deve ter entre 1 e 160 caracteres")
    if recurrence not in {"once", "daily", "weekly"}:
        raise ValueError("Recorrência inválida")
    if job_type not in {"reminder", "maintenance_check"}:
        raise ValueError("Tipo de agendamento não permitido")
    if int(priority) not in range(1, 6):
        raise ValueError("Prioridade deve estar entre 1 e 5")
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError):
        raise ValueError("Fuso horário IANA inválido")
    due = _parse(scheduled_at)
    now = _now()
    if due < now - timedelta(minutes=1):
        raise ValueError("A data do agendamento precisa ser futura")
    job_id = str(uuid.uuid4())
    with _connect() as db:
        db.execute("""INSERT INTO scheduled_jobs
            (id,title,description,job_type,recurrence,next_run_at,timezone_name,created_at,priority,manual_order,project_id,desktop_notification)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (job_id,title,str(description)[:2000],job_type,recurrence,due.isoformat(),timezone_name[:80],now.isoformat(),int(priority),int(manual_order),project_id,int(desktop_notification)))
    return get_job(job_id)


def get_job(job_id):
    with _connect() as db:
        row = db.execute("SELECT * FROM scheduled_jobs WHERE id=?", (job_id,)).fetchone()
    return dict(row) if row else None


def list_jobs(include_disabled=True, limit=100, sort_by="date"):
    query = "SELECT * FROM scheduled_jobs"
    params = []
    if not include_disabled:
        query += " WHERE enabled=1"
    ordering = "priority ASC, manual_order ASC, next_run_at ASC" if sort_by == "priority" else "manual_order ASC, next_run_at ASC" if sort_by == "manual" else "next_run_at ASC"
    query += " ORDER BY " + ordering + " LIMIT ?"
    params.append(max(1,min(int(limit),300)))
    with _connect() as db:
        return [dict(row) for row in db.execute(query,params).fetchall()]


def cancel_job(job_id):
    with _connect() as db:
        cursor = db.execute("UPDATE scheduled_jobs SET enabled=0,paused=0 WHERE id=? AND enabled=1",(job_id,))
    if cursor.rowcount == 0:
        return False
    return True


def set_job_paused(job_id, paused):
    """Change the state of an active job without reviving cancelled or completed jobs."""
    with _connect() as db:
        cursor = db.execute(
            "UPDATE scheduled_jobs SET paused=? WHERE id=? AND enabled=1",
            (int(paused), job_id),
        )
    return cursor.rowcount > 0


def list_notifications(unread_only=False, limit=100):
    query = "SELECT * FROM notifications"
    if unread_only:
        query += " WHERE read_at IS NULL"
    query += " ORDER BY created_at DESC LIMIT ?"
    with _connect() as db:
        return [dict(row) for row in db.execute(query,(max(1,min(int(limit),300)),)).fetchall()]


def mark_notification_read(notification_id):
    with _connect() as db:
        cursor = db.execute("UPDATE notifications SET read_at=? WHERE id=? AND read_at IS NULL",
                            (_now().isoformat(),notification_id))
    return cursor.rowcount > 0


def run_due(now=None):
    """Emit due notifications exactly once per claimed occurrence."""
    current = (now or _now()).astimezone(timezone.utc)
    emitted = []
    desktop_notifications = []
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        rows = db.execute("SELECT * FROM scheduled_jobs WHERE enabled=1 AND paused=0 AND next_run_at<=? ORDER BY next_run_at, id LIMIT 50",
                          (current.isoformat(),)).fetchall()
        for row in rows:
            job = dict(row)
            run_id = str(uuid.uuid4())
            message = job["description"]
            severity = "warning" if job["job_type"] == "maintenance_check" else "info"
            if job["job_type"] == "maintenance_check":
                try:
                    report = collect_maintenance_report()
                    updates = report.get("updates", {})
                    if updates.get("check_available") and updates.get("returncode") == 0:
                        message = (f"Diagnóstico concluído: {updates.get('count', 0)} atualização(ões) listada(s) "
                                   f"na base local de pacotes. NEXUS {report.get('nexus_version', 'desconhecido')}. "
                                   "Nenhuma atualização foi instalada. Abra Maintenance para revisar.")
                    else:
                        message = ("A verificação de manutenção não conseguiu consultar as atualizações: "
                                   + str(updates.get("error") or "resultado indisponível")
                                   + ". Nenhuma alteração foi feita.")
                except Exception as error:
                    logging.getLogger("nexus.scheduler").exception("Scheduled maintenance check failed")
                    message = f"Falha no diagnóstico automático: {type(error).__name__}. Nenhuma alteração foi feita."
            db.execute("INSERT INTO notifications(id,job_id,title,message,created_at,severity) VALUES(?,?,?,?,?,?)",
                       (run_id,job["id"],job["title"],message,current.isoformat(),severity))
            next_run = None
            if job["recurrence"] in {"daily", "weekly"}:
                zone = ZoneInfo(job["timezone_name"])
                local_next = _parse(job["next_run_at"]).astimezone(zone)
                interval = timedelta(days=1 if job["recurrence"] == "daily" else 7)
                local_next = local_next + interval
                # If the machine was offline, emit one catch-up notification and skip missed repeats.
                while local_next.astimezone(timezone.utc) <= current:
                    local_next = local_next + interval
                next_run = local_next.astimezone(timezone.utc).isoformat()
            if next_run:
                db.execute("UPDATE scheduled_jobs SET next_run_at=?,last_run_at=?,run_count=run_count+1 WHERE id=?",
                           (next_run,current.isoformat(),job["id"]))
            else:
                db.execute("UPDATE scheduled_jobs SET enabled=0,last_run_at=?,run_count=run_count+1 WHERE id=?",
                           (current.isoformat(),job["id"]))
            item = {"notification_id":run_id,"job_id":job["id"],"title":job["title"],"message":message,"severity":severity}
            emitted.append(item)
            if job["desktop_notification"]:
                desktop_notifications.append(item)
    for item in desktop_notifications:
        _show_desktop_notification(item["title"], item["message"], item["severity"])
    return emitted


def _show_desktop_notification(title, message, severity="info"):
    """Best-effort desktop notification using a fixed executable and argument vector."""
    executable = shutil.which("notify-send")
    if not executable:
        return False
    urgency = "critical" if severity == "warning" else "normal"
    try:
        result = subprocess.run([executable, "--app-name=NEXUS", f"--urgency={urgency}", "--", title[:160], message[:1000]], capture_output=True, text=True, timeout=5, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        logging.getLogger("nexus.scheduler").exception("Desktop notification failed")
        return False


def _loop():
    try:
        run_due()  # Recover reminders that became due while the machine or service was offline.
    except Exception:
        logging.getLogger("nexus.scheduler").exception("Initial scheduler recovery failed")
    while not _stop.wait(POLL_SECONDS):
        try:
            run_due()
        except Exception:
            logging.getLogger("nexus.scheduler").exception("Scheduler cycle failed")


def start_scheduler():
    global _thread
    init_scheduler()
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop,name="nexus-scheduler",daemon=True)
    _thread.start()


def stop_scheduler():
    _stop.set()
    if _thread and _thread.is_alive():
        _thread.join(timeout=3)
