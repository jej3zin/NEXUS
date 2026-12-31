"""Per-task ownership, independent of Guardian authorization and model admission."""
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import os
from threading import RLock

from nexus.project_activity import activity_lock


class AgentOwnership:
    def __init__(self, path):
        self.path = path.resolve()
        self.pid = os.getpid()
        self.lock = RLock()
        self.held = {}
        self.closed = False

    def file(self, task):
        # Never interpolate a database key as a path component.
        digest = sha256(task.encode("utf-8")).hexdigest()
        return self.path.with_name(self.path.name + ".agent-" + digest)

    def require_open(self):
        if self.closed or self.pid != os.getpid():
            raise PermissionError("Inactive specialist queue owner")

    def owns(self, task):
        self.require_open()
        if task not in self.held:
            return False
        _, identity = self.held[task]
        if not os.path.samestat(identity, self.file(task).lstat()):
            raise PermissionError("Specialist ownership changed")
        return True

    @contextmanager
    def claim(self, task):
        """Enclose admission through COMMIT, retaining the descriptor only on success."""
        with self.lock, ExitStack() as pending:
            self.require_open()
            if task in self.held:
                raise ValueError("Task already owned")
            path = self.file(task)
            if not pending.enter_context(activity_lock(path, temporary=True)):
                raise ValueError("Task already owned")
            identity = path.lstat()
            yield
            self.held[task] = (pending.pop_all(), identity)

    def release(self, task):
        with self.lock:
            self.require_open()
            lease = self.held.pop(task, None)
            if lease:
                lease[0].close()

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.require_open()
            self.closed = True
            with ExitStack() as cleanup:
                while self.held:
                    cleanup.callback(self.held.popitem()[1][0].close)

    def recover(self, db):
        """Caller holds BEGIN IMMEDIATE. Never infer abandonment from age or PID."""
        self.require_open()
        candidates = db.execute("""
            SELECT id FROM agent_tasks
            WHERE state IN ('running','stopping','pausing')
               OR (state IN ('queued','paused') AND id IN (SELECT task_id FROM agent_dot_bindings))
        """).fetchall()
        count = 0
        for row in candidates:
            task = row["id"]
            if self.owns(task):
                continue
            with activity_lock(self.file(task), temporary=True) as free:
                if free:
                    db.execute("UPDATE agent_tasks SET state='interrupted',result=NULL WHERE id=?", (task,))
                    count += 1
        return count
