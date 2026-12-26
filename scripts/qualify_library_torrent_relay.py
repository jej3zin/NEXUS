#!/usr/bin/env python3
"""R5e R11: synthetic native v1 download through an independent fixture relay.

Run only inside a freshly created, loopback-only network namespace with
NEXUS_HOST_NETNS captured by the outer operator shell. No trackers, external
peers, user data, runtime grants or production paths. Native upload prevention,
production isolation and resume through the relay remain separate qualifications.
"""
import hashlib
import os
import re
import socket
import struct
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps/backend"))

from nexus.guardian import Policy, RuntimeGuardian
from nexus.library_torrent_relay_guardian import QUALIFY, guarded_native_fixture_relay
from nexus.library_torrent_wire_policy import HANDSHAKE

PIECE_SIZE = 16384
DATA = b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(2048))
PIECES = tuple(DATA[i:i+PIECE_SIZE] for i in range(0, len(DATA), PIECE_SIZE))
TIMEOUT = 30


def check_namespace():
    host = os.environ.get("NEXUS_HOST_NETNS")
    current = os.readlink("/proc/self/ns/net")
    if not host or not re.fullmatch(r"net:\[\d+\]", host) or host == current:
        raise RuntimeError("Expected operator-created separate network namespace")
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Unexpected interfaces")


def packet(kind, payload=b""):
    return struct.pack(">I", len(payload) + 1) + bytes((kind,)) + payload


def receive(sock, size, *, eof=False):
    data = bytearray()
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            if not data and eof:
                return None
            raise EOFError("Truncated fixture stream")
        data.extend(chunk)
    return bytes(data)


def serve_fixture(sock, info_hash, requested):
    """The synthetic source has no TCP listener of its own."""
    with sock:
        sock.settimeout(TIMEOUT)
        hello = receive(sock, 68)
        if hello[:48] != HANDSHAKE + bytes(8) + info_hash:
            raise ValueError("Invalid normalized handshake")
        sock.sendall(HANDSHAKE + bytes(8) + info_hash + b"-NX0001-" + b"0" * 12)
        count = len(PIECES)
        bitfield = bytes((0xff,)) * (count // 8)
        if count % 8:
            bitfield += bytes((0xff << (8 - count % 8) & 0xff,))
        sock.sendall(packet(5, bitfield))
        interested = False
        while True:
            header = receive(sock, 4, eof=True)
            if header is None:
                return
            size = struct.unpack(">I", header)[0]
            if size == 0:
                continue
            if size not in (1, 13):
                raise ValueError("Unexpected message reached synthetic peer")
            message = receive(sock, size)
            kind = message[0]
            if kind == 2 and size == 1:
                interested = True
                sock.sendall(packet(1))
            elif kind == 3 and size == 1:
                interested = False
            elif kind == 0 and size == 1:
                pass
            elif kind in (6, 8) and size == 13:
                index, offset, length = struct.unpack(">III", message[1:])
                if (index >= count or not 1 <= length <= PIECE_SIZE
                        or offset + length > len(PIECES[index])):
                    raise ValueError("Invalid fixture request")
                if kind == 6:
                    if not interested:
                        raise ValueError("Request before interested")
                    requested.add(index)
                    sock.sendall(packet(7, struct.pack(">II", index, offset)
                                        + PIECES[index][offset:offset+length]))
            else:
                raise ValueError("Forbidden message reached synthetic peer")


def bridge(listener, unix, deadline, *, observe_engine=None):
    """Single accepted loopback connection; pump only between it and the relay."""
    with listener, unix:
        listener.settimeout(max(.1, deadline - time.monotonic()))
        tcp, address = listener.accept()
        listener.close()
        with tcp:
            if address[0] != "127.0.0.1":
                raise ValueError("Unexpected peer")
            for sock in (tcp, unix):
                sock.settimeout(.5)
            failures = []
            def pump(src, dst):
                try:
                    while time.monotonic() < deadline:
                        try:
                            data = src.recv(8192)
                        except socket.timeout:
                            continue
                        if not data:
                            dst.shutdown(socket.SHUT_WR)
                            return
                        if src is tcp and observe_engine is not None:
                            observe_engine(data)
                        dst.sendall(data)
                    raise TimeoutError("Fixture bridge deadline")
                except Exception as exc:
                    failures.append(exc)
                    for sock in (tcp, unix):
                        try:
                            sock.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
            t = threading.Thread(target=pump, args=(tcp, unix), daemon=True)
            t.start()
            pump(unix, tcp)
            t.join(max(.1, deadline - time.monotonic() + 1))
            if t.is_alive():
                raise TimeoutError("Fixture bridge did not stop")
            if failures:
                raise failures[0]


def fixture_info(lt):
    # Explicit single-file v1 metainfo, no tracker/web seed or external source.
    metadata = {b"name": b"fixture.bin", b"length": len(DATA),
                b"piece length": PIECE_SIZE,
                b"pieces": b"".join(hashlib.sha1(piece).digest() for piece in PIECES)}
    info_hash = hashlib.sha1(bytes(lt.bencode(metadata))).digest()
    info = lt.torrent_info(lt.bdecode(lt.bencode({b"info": metadata})))
    return info, info_hash


def native_settings():
    return {"enable_dht": False, "enable_lsd": False, "enable_upnp": False,
            "enable_natpmp": False, "enable_incoming_tcp": False,
            "enable_incoming_utp": False, "enable_outgoing_utp": False,
            "enable_outgoing_tcp": True, "listen_interfaces": "127.0.0.1:0",
            "out_enc_policy": 2, "in_enc_policy": 2, "proxy_type": 0,
            "connections_limit": 4}


def main():
    check_namespace()
    import libtorrent as lt
    info, info_hash = fixture_info(lt)
    settings = native_settings()
    with tempfile.TemporaryDirectory(prefix="nexus-native-relay-") as tmp:
        root = Path(tmp)
        dst = root / "destination"
        dst.mkdir(mode=0o700)
        guardian = RuntimeGuardian(root / "guardian.sqlite",
                                   Policy(allowed=frozenset({QUALIFY})))
        fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
        errors, threads, requested = [], [], set()
        stop = threading.Event()
        session = target = None
        # All source bytes are served through anonymous Unix sockets only.
        a, engine = socket.socketpair()
        b, peer = socket.socketpair()
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        deadline = time.monotonic() + TIMEOUT

        def start(function, *args, **kwargs):
            def run():
                try:
                    function(*args, **kwargs)
                except Exception as exc:
                    errors.append((function.__name__, exc))
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            threads.append(thread)

        try:
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            endpoint = listener.getsockname()
            session = lt.session(settings)
            actual = session.get_settings()
            if any(actual[key] != value for key, value in settings.items()):
                raise RuntimeError("Native settings mismatch")
            p = lt.add_torrent_params()
            p.ti = info
            p.save_path = str(dst)
            f = lt.torrent_flags
            p.flags = ((p.flags | f.disable_dht | f.disable_lsd | f.disable_pex)
                       & ~(f.paused | f.auto_managed))
            start(serve_fixture, b, info_hash, requested)
            start(guarded_native_fixture_relay, guardian, fd, engine, peer,
                  info_hash=info_hash, piece_lengths=tuple(map(len, PIECES)),
                  cancelled=stop.is_set, timeout_seconds=TIMEOUT)
            start(bridge, listener, a, deadline)
            target = session.add_torrent(p)
            target.connect_peer(endpoint)
            while not target.status().is_seeding:
                if errors:
                    raise RuntimeError(f"Fixture worker failure: {errors}")
                if time.monotonic() >= deadline:
                    raise TimeoutError("Native mediated download")
                time.sleep(.05)
            target.pause()
            session.pause()
            for thread in threads:
                thread.join(max(.1, deadline - time.monotonic() + 1))
            if any(thread.is_alive() for thread in threads) or errors:
                raise RuntimeError(f"Fixture teardown failed: {errors}")
            if requested != set(range(len(PIECES))):
                raise RuntimeError("Synthetic relay did not serve every piece")
            if (dst / "fixture.bin").read_bytes() != DATA:
                raise RuntimeError("Native file mismatch")
            if not guardian.audit(action=QUALIFY, decision="allow"):
                raise RuntimeError("Guardian authorization was not audited")
            print("PASS: native transfer mediated by Guardian and synthetic Unix peer")
            print("SHA-256:", hashlib.sha256(DATA).hexdigest())
            print("NOTE: native upload challenge, resume and production isolation not qualified")
            print("=== R5e R11 NATIVE TRANSFER PASS ===")
        finally:
            stop.set()
            if session is not None:
                session.pause()
                if target is not None:
                    session.remove_torrent(target)
            for sock in (listener, a, b, engine, peer):
                sock.close()
            for thread in threads:
                thread.join(2)
            os.close(fd)


if __name__ == "__main__":
    main()
