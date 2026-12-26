"""Shared stdlib-only loopback bridge for isolated synthetic native fixtures."""
import socket
import threading
import time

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


def native_settings():
    return {"enable_dht": False, "enable_lsd": False, "enable_upnp": False,
            "enable_natpmp": False, "enable_incoming_tcp": False,
            "enable_incoming_utp": False, "enable_outgoing_utp": False,
            "enable_outgoing_tcp": True, "listen_interfaces": "127.0.0.1:0",
            "out_enc_policy": 2, "in_enc_policy": 2, "proxy_type": 0,
            "connections_limit": 4}
