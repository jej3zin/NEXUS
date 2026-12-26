#!/usr/bin/env python3
"""Operator acceptance fixture; run only in a fresh isolated network namespace."""
import hashlib
import os
import re
from pathlib import Path
import socket
import tempfile
import time
import libtorrent as lt

def main():
    host = os.environ.get("NEXUS_HOST_NETNS")
    if not host or not re.fullmatch(r"net:\[\d+\]", host) or host == os.readlink("/proc/self/ns/net"):
        raise RuntimeError("Expected operator-created separate network namespace")
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Unexpected network interfaces")
    settings = dict(enable_dht=False, enable_lsd=False, enable_upnp=False,
                    enable_natpmp=False, listen_interfaces="127.0.0.1:0",
                    connections_limit=4, enable_outgoing_utp=False,
                    enable_incoming_utp=False)
    with tempfile.TemporaryDirectory(prefix="nexus-torrent-fixture-") as tmp:
        root = Path(tmp)
        src, dst = root/"source", root/"destination"
        src.mkdir()
        dst.mkdir()
        data = bytes(range(256))*1024
        (src/"fixture.bin").write_bytes(data)
        fs = lt.file_storage()
        fs.add_file("fixture.bin", len(data))
        creator = lt.create_torrent(fs, 16384, lt.create_torrent.v1_only)
        lt.set_piece_hashes(creator, str(src))
        info = lt.torrent_info(creator.generate())
        seed, client = lt.session(settings), lt.session(settings)
        try:
            def add(session, directory):
                p = lt.add_torrent_params()
                p.ti = info
                p.save_path = str(directory)
                f = lt.torrent_flags
                p.flags = (p.flags | f.disable_dht | f.disable_lsd | f.disable_pex) & ~(f.paused | f.auto_managed)
                return session.add_torrent(p)
            source = add(seed, src)
            target = add(client, dst)
            deadline = time.monotonic()+45
            while not source.status().is_seeding:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Synthetic seed verification")
                time.sleep(.1)
            target.connect_peer(("127.0.0.1", seed.listen_port()))
            while not target.status().is_seeding:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Synthetic transfer")
                time.sleep(.1)
            target.pause()
            client.pause()
            actual = (dst/"fixture.bin").read_bytes()
            assert hashlib.sha256(actual).digest() == hashlib.sha256(data).digest()
            assert (src/"fixture.bin").read_bytes() == data
            print("PASS: synthetic transfer, SHA-256, source preserved")
            print("NOTE: upload prevention and resume not qualified by this test")
        finally:
            client.pause()
            seed.pause()

if __name__ == "__main__":
    main()
