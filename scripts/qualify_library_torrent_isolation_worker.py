"""Trusted R14 synthetic worker, executed only by the isolated fixture launcher."""
import errno
import hashlib
import json
import os
import socket
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

# -I deliberately ignores caller PYTHONPATH. Only this read-only helper is used.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from qualify_library_torrent_transport import bridge, native_settings


def require(condition, label):
    if not condition:
        raise RuntimeError(label)


def denied_connect(family, address):
    with socket.socket(family, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        try:
            s.connect(address)
        except OSError as exc:
            # Timeout alone is not isolation evidence for a local listening peer.
            if exc.errno not in (errno.ECONNREFUSED, errno.ENOENT, errno.EACCES,
                                 errno.EPERM, errno.ENETUNREACH, errno.EHOSTUNREACH,
                                 errno.EADDRNOTAVAIL):
                raise
        else:
            raise RuntimeError("Outer decoy reachable")


def raw_denied():
    for family, protocol in ((socket.AF_INET, socket.IPPROTO_RAW),
                             (socket.AF_PACKET, socket.htons(3))):
        try:
            s = socket.socket(family, socket.SOCK_RAW, protocol)
        except OSError as exc:
            if exc.errno not in (errno.EPERM, errno.EACCES, errno.EAFNOSUPPORT,
                                 errno.EPROTONOSUPPORT):
                raise
        else:
            s.close()
            raise RuntimeError("Raw sockets available")


def probe(spec):
    netns = os.readlink("/proc/self/ns/net")
    require(netns != spec["outer_netns"], "Network namespace was not separated")
    require({name for _, name in socket.if_nameindex()} == {"lo"}, "Unexpected interface")
    status = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines()
                  if ":" in line)
    require(status["NoNewPrivs"].strip() == "1", "NoNewPrivileges missing")
    require(all(int(status[key], 16) == 0 for key in ("CapEff", "CapPrm", "CapAmb")),
            "Unexpected effective, permitted or ambient capabilities")
    require(not Path(spec["canary"]).exists(), "Outer private path visible")
    require("NEXUS_ISOLATION_SENTINEL" not in os.environ, "Outer environment visible")
    for entry in os.listdir("/proc/self/fd"):
        fd = int(entry)
        if fd > 2:
            try:
                os.fstat(fd)
            except OSError as exc:
                if exc.errno != errno.EBADF:
                    raise
            else:
                raise RuntimeError("Unexpected inherited descriptor")
    require(stat.S_ISSOCK(os.fstat(0).st_mode), "Missing relay ingress socket")
    require(all(stat.S_ISFIFO(os.fstat(fd).st_mode) for fd in (1, 2)),
            "Worker reporting descriptors are not pipes")
    denied_connect(socket.AF_INET, ("127.0.0.1", spec["tcp4"]))
    if spec["tcp6"] is not None:
        denied_connect(socket.AF_INET6, ("::1", spec["tcp6"]))
    denied_connect(socket.AF_UNIX, spec["unix_path"])
    denied_connect(socket.AF_UNIX, spec["unix_abstract"])
    # A datagram send may succeed locally even when no receiver exists. The
    # outer controller independently verifies that no datagram reached its decoy.
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        udp.settimeout(1)
        udp.sendto(b"R14 synthetic probe", ("127.0.0.1", spec["udp4"]))
    raw_denied()
    nested = subprocess.run(["/usr/bin/unshare", "--user", "/usr/bin/true"],
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=3)
    require(nested.returncode != 0, "Nested user namespace unexpectedly permitted")
    return netns


def download(spec, unix):
    import libtorrent as lt
    metadata = bytes.fromhex(spec["metadata"])
    info = lt.torrent_info(lt.bdecode(metadata))
    settings = native_settings()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    session = target = None
    errors = []
    deadline = time.monotonic() + 25
    thread = None
    resume_count = None
    if "resume_size" in spec:
        size = spec["resume_size"]
        require(type(size) is int and 0 <= size < spec["size"] and size % 16384 == 0,
                "Invalid resume boundary")
        resume_count = size // 16384
        seed = Path("/destination/fixture.bin")
        if size:
            data = seed.read_bytes()
            require(len(data) == spec["size"]
                    and hashlib.sha256(data[:size]).hexdigest() == spec["resume_sha256"]
                    and not any(data[size:]), "Native disk seed failed verification")
        else:
            require(not seed.exists(), "Unexpected native disk seed")
    try:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        endpoint = listener.getsockname()
        session = lt.session(settings)
        actual = session.get_settings()
        require(all(actual[key] == value for key, value in settings.items()),
                "Native settings mismatch")
        p = lt.add_torrent_params()
        p.ti = info
        p.save_path = "/destination"
        f = lt.torrent_flags
        p.flags = ((p.flags | f.disable_dht | f.disable_lsd | f.disable_pex)
                   & ~(f.paused | f.auto_managed | f.seed_mode |
                       f.upload_mode | f.no_verify_files))
        if resume_count == 0:
            p.piece_priorities = [7, 7, 1, 1]
        def run():
            try:
                bridge(listener, unix, deadline)
            except Exception as exc:
                errors.append(exc)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        target = session.add_torrent(p)
        if resume_count is not None:
            expected = frozenset(range(resume_count))
            while (int(target.status().state) != 3 or
                   frozenset(i for i in range(info.num_pieces()) if target.have_piece(i)) != expected):
                if errors or time.monotonic() >= deadline:
                    raise RuntimeError("Native disk recheck did not establish exact saved pieces")
                time.sleep(.05)
        target.connect_peer(endpoint)
        while not target.status().is_seeding:
            if errors:
                raise RuntimeError(f"Worker bridge failed: {errors}")
            if time.monotonic() >= deadline:
                raise TimeoutError("Isolated native transfer deadline")
            time.sleep(.05)
        target.pause()
        session.pause()
        thread.join(max(.1, deadline - time.monotonic() + 1))
        require(not thread.is_alive() and not errors, f"Worker bridge teardown: {errors}")
        data = Path("/destination/fixture.bin").read_bytes()
        require(len(data) == spec["size"] and hashlib.sha256(data).hexdigest() == spec["sha256"],
                "Worker fixture mismatch")
        return hashlib.sha256(data).hexdigest(),resume_count
    finally:
        if session is not None:
            session.pause()
            if target is not None:
                session.remove_torrent(target)
        listener.close()
        unix.close()
        if thread is not None:
            thread.join(2)


def main():
    spec = json.loads(sys.argv[1])
    netns = probe(spec)
    unix = socket.socket(fileno=0)
    with unix:
        require(unix.getsockopt(socket.SOL_SOCKET, socket.SO_DOMAIN) == socket.AF_UNIX
                and unix.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_STREAM
                and not unix.getsockname() and not unix.getpeername(),
                "Invalid inherited relay endpoint")
        digest,rechecked = download(spec, unix)
    report = {"netns": netns, "sha256": digest, "tcp4": True,
                      "tcp6": spec["tcp6"] is not None, "udp4_probe": True,
                      "unix_path": True, "unix_abstract": True,
                      "private_path": True, "environment": True,
                      "raw_denied": True, "nested_userns_denied": True,
                      "descriptor_inventory": True}
    if rechecked is not None:
        report["rechecked_pieces"] = rechecked
    print(json.dumps(report,separators=(",", ":")))


if __name__ == "__main__":
    main()
