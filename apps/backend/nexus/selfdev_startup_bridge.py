"""Fixed, local startup request protocol. No execution authority is transferred.

Deployment must provision the socket and a separate maintenance account. The
server chooses the installed revision, source and policy independently.
"""
import asyncio
import logging
import os
from pathlib import Path
import socket
import stat
import struct

from nexus.selfdev_startup_summary import MAX_BYTES, encode_reports, decode_reports

SOCKET_PATH = Path('/run/nexus-maintenance/startup.sock')
REQUEST = b'S'
REPORT_REQUEST = b'R'
REPLIES = {b'A': 'accepted', b'B': 'busy', b'D': 'blocked'}
logger = logging.getLogger(__name__)


def _peer_uid(sock):
    return struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def _endpoint():
    # /run is root-controlled; the dedicated service owns its final directory.
    # The app cannot replace the directory or socket, and no NSS lookup is used.
    for parent in reversed(SOCKET_PATH.parent.parents):
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise PermissionError('Unsafe maintenance socket ancestor')
    directory = SOCKET_PATH.parent.lstat()
    uid = directory.st_uid
    if (not stat.S_ISDIR(directory.st_mode) or directory.st_mode & 0o022
            or uid in (0, os.getuid())):
        raise PermissionError('Independent maintenance socket directory required')
    info = SOCKET_PATH.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != uid:
        raise PermissionError('Unsafe maintenance socket')
    return SOCKET_PATH, uid


async def request_startup():
    """Distinguish safe pre-send failures from uncertain delivery."""
    submitted = False

    async def exchange():
        nonlocal submitted
        path, uid = _endpoint()
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.setblocking(False)
            await loop.sock_connect(sock, str(path))
            if _peer_uid(sock) != uid:
                return 'blocked'
            # A failed or timed-out send may already have delivered the request.
            submitted = True
            await loop.sock_sendall(sock, REQUEST)
            return REPLIES.get(await loop.sock_recv(sock, 1), 'unknown')
    try:
        return await asyncio.wait_for(exchange(), timeout=1.0)
    except PermissionError:
        return 'unknown' if submitted else 'blocked'
    except (OSError, KeyError, TimeoutError):
        return 'unknown' if submitted else 'unavailable'


async def request_reports():
    """Return terminal summaries or None if the trusted endpoint is unavailable."""
    async def exchange():
        path, uid = _endpoint()
        reader, writer = await asyncio.open_unix_connection(path)
        try:
            if _peer_uid(writer.get_extra_info('socket')) != uid:
                return None
            writer.write(REPORT_REQUEST)
            await writer.drain()
            size = struct.unpack('!I', await reader.readexactly(4))[0]
            if not 0 < size <= MAX_BYTES:
                return None
            return decode_reports(await reader.readexactly(size))
        finally:
            writer.close()
    try:
        return await asyncio.wait_for(exchange(), timeout=2.0)
    except (OSError, ValueError, KeyError, TypeError, TimeoutError, asyncio.IncompleteReadError):
        return None


async def send_availability(token):
    """Send only a fixed availability token; this cannot launch a job."""
    async def exchange():
        path, uid = _endpoint()
        reader, writer = await asyncio.open_unix_connection(path)
        try:
            if _peer_uid(writer.get_extra_info('socket')) != uid:
                return False
            writer.write(b'H' + token)
            await writer.drain()
            return await reader.readexactly(1) == b'A'
        finally:
            writer.close()
    try:
        return await asyncio.wait_for(exchange(), timeout=1.0)
    except (OSError, ValueError, TimeoutError, asyncio.IncompleteReadError):
        return False


class StartupInbox:
    """Trusted daemon-side handler, not a daemon or deployment provisioner.

    Only a fixed request from the configured application UID is accepted.
    The callback is installed by the independent maintainer; no client data
    reaches it. Cross-process deduplication remains the journal's job.
    """
    def __init__(self, *, application_uid, validate, authorize, reports=None, worker_uid=None, lease=None, availability=None, prepare=None):
        if type(application_uid) is not int or application_uid <= 0 or application_uid == os.getuid():
            raise ValueError('Distinct non-root application identity required')
        self.application_uid = application_uid
        self.validate = validate
        self.authorize = authorize
        self.active = None
        self.reports = reports
        self.reading = False
        self.worker_uid = worker_uid
        self.lease = lease
        self.leasing = False
        self.availability = availability
        self.prepare = prepare

    async def _run(self, validation):
        try:
            await asyncio.to_thread(validation)
        except Exception:
            logger.warning('Independent startup validation failed')

    async def handle(self, reader, writer):
        try:
            uid = _peer_uid(writer.get_extra_info('socket'))
            if uid == self.worker_uid and uid != self.application_uid and self.lease is not None:
                if self.leasing:
                    return
                self.leasing = True
                try:
                    data = await asyncio.wait_for(reader.readexactly(65), timeout=0.75)
                    if data[:1] != b'V':
                        return
                    try:
                        await asyncio.to_thread(self.lease, data[1:])
                        reply = b'A'
                    except PermissionError:
                        reply = b'D'
                    writer.write(reply)
                    await asyncio.wait_for(writer.drain(), timeout=0.75)
                finally:
                    self.leasing = False
                return
            if uid != self.application_uid:
                return
            request = await asyncio.wait_for(reader.readexactly(1), timeout=1.0)
            if request == b'H' and self.availability is not None:
                token = await asyncio.wait_for(reader.readexactly(64), timeout=0.75)
                try:
                    self.availability(token)
                except ValueError:
                    return
                writer.write(b'A')
                await asyncio.wait_for(writer.drain(), timeout=0.75)
                return
            if request == REPORT_REQUEST:
                if self.reading or self.reports is None:
                    payload = b''
                else:
                    self.reading = True
                    try:
                        payload = encode_reports(await asyncio.to_thread(self.reports))
                    except Exception:
                        payload = b''
                    finally:
                        self.reading = False
                writer.write(struct.pack('!I', len(payload)) + payload)
                await asyncio.wait_for(writer.drain(), timeout=1.0)
                return
            if request != REQUEST:
                return
            try:
                self.authorize()
            except PermissionError:
                reply = b'D'
            else:
                if self.active is not None and not self.active.done():
                    reply = b'B'
                else:
                    try:
                        validation = self.prepare() if self.prepare is not None else self.validate
                    except PermissionError:
                        reply = b'D'
                    else:
                        self.active = asyncio.create_task(self._run(validation))
                        reply = b'A'
            writer.write(reply)
            await asyncio.wait_for(writer.drain(), timeout=1.0)
        except (OSError, TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=1.0)
            except (OSError, TimeoutError):
                pass
