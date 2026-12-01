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

SOCKET_PATH = Path('/run/nexus-maintenance/startup.sock')
REQUEST = b'S'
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
    """Best-effort bounded request; accepted does not mean validated."""
    async def exchange():
        path, uid = _endpoint()
        loop = asyncio.get_running_loop()
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.setblocking(False)
            await loop.sock_connect(sock, str(path))
            if _peer_uid(sock) != uid:
                return 'blocked'
            await loop.sock_sendall(sock, REQUEST)
            return REPLIES.get(await loop.sock_recv(sock, 1), 'unavailable')
    try:
        return await asyncio.wait_for(exchange(), timeout=1.0)
    except PermissionError:
        return 'blocked'
    except (OSError, KeyError, TimeoutError):
        return 'unavailable'


class StartupInbox:
    """Trusted daemon-side handler, not a daemon or deployment provisioner.

    Only a fixed request from the configured application UID is accepted.
    The callback is installed by the independent maintainer; no client data
    reaches it. Cross-process deduplication remains the journal's job.
    """
    def __init__(self, *, application_uid, validate, authorize):
        if type(application_uid) is not int or application_uid <= 0 or application_uid == os.getuid():
            raise ValueError('Distinct non-root application identity required')
        self.application_uid = application_uid
        self.validate = validate
        self.authorize = authorize
        self.active = None

    async def _run(self):
        try:
            await asyncio.to_thread(self.validate)
        except Exception:
            logger.warning('Independent startup validation failed')

    async def handle(self, reader, writer):
        try:
            if _peer_uid(writer.get_extra_info('socket')) != self.application_uid:
                return
            if await asyncio.wait_for(reader.readexactly(1), timeout=1.0) != REQUEST:
                return
            try:
                self.authorize()
            except PermissionError:
                reply = b'D'
            else:
                if self.active is not None and not self.active.done():
                    reply = b'B'
                else:
                    self.active = asyncio.create_task(self._run())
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
