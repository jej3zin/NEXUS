"""Live maintenance authorization for a single already approved worker job.

A grant exists only in the running daemon. Loss of contact is terminal for
this worker invocation. This is cooperative revocation, not containment.
"""
from hashlib import sha256
import socket
from time import monotonic
from threading import Lock

from nexus.selfdev_startup_bridge import _endpoint, _peer_uid
from nexus.selfdev_worker_trigger import _payload, _directory, _read, ROOT


def job_token(job):
    return sha256(_payload(job)).hexdigest().encode('ascii')


class WorkerGrant:
    def __init__(self):
        self.lock = Lock()
        self.current = None

    def arm(self, job, authorize):
        with self.lock:
            # A replacement that fails authorization must not preserve a stale grant.
            self.current = None
            authorize()
            # Job is the immutable approved configuration. Retain only its bounded
            # marker, not the potentially large source and dependency inventories.
            payload = _payload(job)
            token = sha256(payload).hexdigest().encode('ascii')
            authorize()
            self.current = (job.maintenance_uid, token, payload, authorize)

    def revoke(self):
        with self.lock:
            self.current = None

    def require(self, token):
        with self.lock:
            if self.current is None or self.current[1] != token:
                raise PermissionError('No live job grant')
            uid, _, payload, authorize = self.current
            try:
                authorize()
                root, group = _directory(ROOT, uid)
                if _read(root, uid, group) != payload:
                    raise PermissionError('Request changed')
                authorize()
            except Exception as exc:
                self.current = None
                raise PermissionError('Maintenance grant revoked') from exc


class WorkerLease:
    def __init__(self, job):
        self.uid = job.maintenance_uid
        self.token = job_token(job)
        self.next_check = 0.0
        self.revoked = False

    def cancelled(self):
        if self.revoked:
            return True
        if monotonic() < self.next_check:
            return False
        try:
            path, uid = _endpoint()
            if uid != self.uid:
                raise PermissionError('Unexpected maintenance identity')
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.settimeout(0.75)
                client.connect(str(path))
                if _peer_uid(client) != self.uid:
                    raise PermissionError('Unexpected maintenance peer')
                client.sendall(b'V' + self.token)
                if client.recv(1) != b'A':
                    raise PermissionError('Maintenance grant denied')
        except (OSError, ValueError):
            self.revoked = True
        self.next_check = monotonic() + 1.0
        return self.revoked
