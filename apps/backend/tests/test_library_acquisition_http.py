from contextlib import contextmanager, closing
import hashlib
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import ssl
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
import unittest
from unittest.mock import patch

from nexus.guardian import Policy as GuardianPolicy, RuntimeGuardian
from nexus import library_acquisition_queue as queue
from nexus import library_acquisition_guardian as gates
from nexus import library_acquisition_http as http
from nexus.library_acquisition_state import Event as JobEvent, State
from nexus.library_quarantine_worker import WorkerBusy, worker_lease

BODY = b"NEXUS harmless HTTP qualification fixture"
DIGEST = hashlib.sha256(BODY).hexdigest()
ETAG = '"fixture-v1"'
STOP = lambda: False


def response(body=BODY, *, status="200 OK", headers=None):
    records = headers if headers is not None else [
        ("Content-Length", str(len(body))), ("ETag", ETAG), ("Connection", "close")]
    return ("HTTP/1.1 " + status + "\r\n" +
            "".join(f"{k}: {v}\r\n" for k, v in records) + "\r\n").encode() + body


@contextmanager
def fixture_server(payload, tls=None):
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(.1)
    stop = Event()
    accepted = Event()
    requests = []

    def serve():
        conn = None
        try:
            while not stop.is_set():
                try:
                    conn, _ = listener.accept()
                    break
                except socket.timeout:
                    continue
            if conn is None:
                return
            accepted.set()
            conn.settimeout(3)
            if tls is not None:
                conn = tls.wrap_socket(conn, server_side=True)
            request = bytearray()
            while b"\r\n\r\n" not in request and len(request) < 4096:
                chunk = conn.recv(4096)
                if not chunk:
                    return
                request.extend(chunk)
            requests.append(bytes(request))
            if callable(payload):
                payload(conn, stop)
            else:
                conn.sendall(payload)
            if tls is not None:
                # Send TLS close_notify; the client may close rather than unwrap.
                conn.settimeout(.5)
                try:
                    raw = conn.unwrap()
                    raw.close()
                except (OSError, ssl.SSLError):
                    pass
        except (OSError, ssl.SSLError):
            pass
        finally:
            if conn is not None:
                conn.close()

    thread = Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield listener.getsockname()[1], accepted, requests
    finally:
        stop.set()
        thread.join(4)
        listener.close()
        if thread.is_alive():
            raise RuntimeError("HTTP fixture thread did not stop")


class HTTPTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.private = self.root / "queue"
        self.private.mkdir(mode=0o700)
        self.db = sqlite3.connect(self.private / "queue.sqlite", timeout=.15)
        self.addCleanup(self.db.close)
        queue.initialize(self.db)
        self.fd = os.open(self.private, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, self.fd)
        self.guardian = RuntimeGuardian(self.root / "guardian.sqlite",
            GuardianPolicy(allowed=frozenset({gates.ENQUEUE, http.QUALIFY,
                "guardian.stop", "guardian.resume", gates.RECOVER})))
        self.counter = 0

    def setup_job(self, port, *, scheme=queue.Protocol.HTTP, pem=None,
                  timeout=3, size=len(BODY), digest=DIGEST, etag=ETAG, path="/fixture"):
        source = http.Source(scheme, port, path, size, digest, etag)
        ca = hashlib.sha256(pem.encode("ascii")).hexdigest() if pem is not None else None
        policy = http.Policy(source.digest, max(1, size), timeout, ca)
        self.counter += 1
        request_id = f"{self.counter:032x}"
        gates.guarded_enqueue(self.guardian, self.db, request_id, source.protocol,
            source.digest, policy.digest, policy.max_bytes, cancelled=STOP)
        self.db.execute("BEGIN IMMEDIATE")
        queue.apply_event(self.db, request_id, 0, JobEvent.START)
        self.db.commit()
        return request_id, source, policy

    def fetch(self, job, **kwargs):
        request_id, source, policy = job
        options = dict(source=source, policy=policy, cancelled=STOP)
        options.update(kwargs)
        return http.guarded_fetch_fixture(self.guardian, self.db, self.fd, request_id,
                                           1, **options)

    def test_real_http_exact_digest_no_publication(self):
        with fixture_server(response()) as (port, accepted, requests):
            job = self.setup_job(port)
            result = self.fetch(job)
            self.assertTrue(accepted.is_set())
            self.assertEqual(result.data, BODY)
            self.assertEqual(result.sha256, DIGEST)
            self.assertEqual(result.status, 200)
            self.assertEqual(requests, [
                f"GET /fixture HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n"
                "Accept-Encoding: identity\r\n\r\n".encode()])
            self.assertEqual(queue._get(self.db, job[0]).state, State.TRANSFERRING)
            self.assertEqual(self.db.execute("SELECT count(*) FROM acquisition_partials").fetchone()[0], 0)
            self.assertTrue(self.guardian.audit(action=http.QUALIFY))

    def test_no_dns_proxy_or_environment_routing(self):
        with fixture_server(response()) as (port, _, requests):
            job = self.setup_job(port)
            with patch.dict(os.environ, {"HTTP_PROXY": "http://127.0.0.1:1",
                                          "HTTPS_PROXY": "http://127.0.0.1:1",
                                          "ALL_PROXY": "http://127.0.0.1:1"}), patch.object(
                    socket, "getaddrinfo", side_effect=AssertionError("DNS not permitted")):
                self.assertEqual(self.fetch(job).data, BODY)
            self.assertTrue(requests[0].startswith(b"GET /fixture HTTP/1.1"))

    def test_verified_range_resume(self):
        prefix = BODY[:5]
        rest = BODY[5:]
        packet = response(rest, status="206 Partial Content", headers=[
            ("Content-Length", str(len(rest))), ("ETag", ETAG),
            ("Content-Range", f"bytes 5-{len(BODY)-1}/{len(BODY)}")])
        with fixture_server(packet) as (port, _, requests):
            result = self.fetch(self.setup_job(port), prefix=prefix,
                                prefix_sha256=hashlib.sha256(prefix).hexdigest())
            self.assertEqual(result.data, BODY)
            self.assertEqual(result.status, 206)
            self.assertIn(b"Range: bytes=5-\r\nIf-Range: " + ETAG.encode(), requests[0])

    def test_range_mismatch_ignored_range_or_changed_entity_refused(self):
        prefix = BODY[:5]
        rest = BODY[5:]
        packets = [response(),
                   response(rest, status="206 Partial Content", headers=[
                       ("Content-Length", str(len(rest))), ("Content-Range", "bytes 4-9/10"),
                       ("ETag", ETAG)]),
                   response(rest, status="206 Partial Content", headers=[
                       ("Content-Length", str(len(rest))), ("Content-Range", f"bytes 5-{len(BODY)-1}/{len(BODY)}"),
                       ("ETag", '"changed"')])]
        for packet in packets:
            with self.subTest(packet=packet[:80]), fixture_server(packet) as (port, _, _):
                with self.assertRaises(ValueError):
                    self.fetch(self.setup_job(port), prefix=prefix,
                               prefix_sha256=hashlib.sha256(prefix).hexdigest())

    def test_bad_prefix_before_socket(self):
        with fixture_server(response()) as (port, accepted, _):
            job = self.setup_job(port)
            with self.assertRaises(ValueError):
                self.fetch(job, prefix=b"abc", prefix_sha256="0"*64)
            self.assertFalse(accepted.wait(.1))

    def test_reject_redirect_no_follow(self):
        with fixture_server(response()) as (target_port, target_accepted, _):
            packet = response(b"", status="302 Found", headers=[
                ("Location", f"http://127.0.0.1:{target_port}/fixture"), ("Content-Length", "0")])
            with fixture_server(packet) as (port, _, _):
                with self.assertRaises(ValueError):
                    self.fetch(self.setup_job(port))
            self.assertFalse(target_accepted.wait(.1))

    def test_reject_invalid_framing_encoding_and_headers(self):
        base = [("Content-Length", str(len(BODY))), ("ETag", ETAG)]
        cases = [
            base+[("Transfer-Encoding", "chunked")],
            base+[("Content-Length", str(len(BODY)))],
            base+[("Content-Encoding", "gzip")],
            base+[("Content-Range", f"bytes 0-{len(BODY)-1}/{len(BODY)}")],
            base+[("Trailer", "Digest")],
            [("ETag", ETAG)],
            [("Content-Length", "1"), ("ETag", ETAG)],
            [("Content-Length", str(len(BODY))), ("ETag", "W/"+ETAG)],
            base+[("X-Large", "x"*http.MAX_HEADERS)],
            base+[("X-Fold", "a\r\n b")],
        ]
        for headers in cases:
            with self.subTest(headers=[k for k, _ in headers]), fixture_server(
                    response(headers=headers)) as (port, _, _):
                with self.assertRaises(ValueError):
                    self.fetch(self.setup_job(port))

    def test_truncated_excess_and_wrong_digest(self):
        headers = [("Content-Length", str(len(BODY))), ("ETag", ETAG)]
        for body in (BODY[:-1], BODY+b"x", b"x"*len(BODY)):
            with self.subTest(size=len(body)), fixture_server(
                    response(body, headers=headers)) as (port, _, _):
                with self.assertRaises(ValueError):
                    self.fetch(self.setup_job(port))

    def test_empty_content(self):
        with fixture_server(response(b"")) as (port, _, _):
            result = self.fetch(self.setup_job(port, size=0,
                digest=hashlib.sha256(b"").hexdigest()))
            self.assertEqual(result.data, b"")

    def test_guardian_denial_cancel_and_binding_no_connection(self):
        with fixture_server(response()) as (port, accepted, _):
            job = self.setup_job(port)
            denied = RuntimeGuardian(self.root / "denied.sqlite", GuardianPolicy())
            with self.assertRaises(PermissionError):
                http.guarded_fetch_fixture(denied, self.db, self.fd, job[0], 1,
                    source=job[1], policy=job[2], cancelled=STOP)
            with self.assertRaises(InterruptedError):
                self.fetch(job, cancelled=lambda: True)
            swapped = http.Source(queue.Protocol.HTTP, port, "/different", len(BODY), DIGEST, ETAG)
            other_policy = http.Policy(swapped.digest, len(BODY), 3)
            with self.assertRaises(PermissionError):
                self.fetch(job, source=swapped, policy=other_policy)
            self.assertFalse(accepted.wait(.1))

    def test_lock_blocks_recovery_and_second_qualification(self):
        with fixture_server(response()) as (port, accepted, _):
            job = self.setup_job(port)
            with worker_lease(self.fd):
                with self.assertRaises(WorkerBusy):
                    self.fetch(job)
            self.assertFalse(accepted.wait(.1))
            checked = []
            def during(conn, stop):
                try:
                    # Separate connection/Guardian for the real concurrent contender.
                    with closing(sqlite3.connect(self.private / "queue.sqlite", timeout=.15)) as other:
                        gates.guarded_recover(self.guardian, other, self.fd, job[0], 1, cancelled=STOP)
                except WorkerBusy:
                    checked.append(True)
                conn.sendall(response())
            # Start a different controlled server and authorized job.
            with fixture_server(during) as (p2, _, _):
                self.counter += 1
                job = self.setup_job(p2)
                self.assertEqual(self.fetch(job).data, BODY)
            self.assertEqual(checked, [True])

    def test_revocation_during_response(self):
        def partial(conn, stop):
            conn.sendall(response()[:-4])
            self.guardian.set_stopped(True)
            stop.wait(2)
        with fixture_server(partial) as (port, _, _):
            job = self.setup_job(port)
            with self.assertRaises(InterruptedError):
                self.fetch(job)
        self.assertEqual(self.db.execute("SELECT count(*) FROM acquisition_partials").fetchone()[0], 0)
        self.guardian.set_stopped(False)
        with worker_lease(self.fd):
            pass

    def test_header_and_body_deadline_including_slow_drip(self):
        def slow_header(conn, stop):
            for c in response():
                if stop.wait(.15):
                    return
                conn.sendall(bytes([c]))
        def slow_body(conn, stop):
            conn.sendall(response()[:-2])
            stop.wait(3)
        for sender in (slow_header, slow_body):
            with self.subTest(sender=sender.__name__), fixture_server(sender) as (port, _, _):
                job = self.setup_job(port, timeout=1)
                start = monotonic()
                with self.assertRaises(TimeoutError):
                    self.fetch(job)
                self.assertLess(monotonic()-start, 2.5)

    def test_invalid_source_path_policy_and_port(self):
        for path in ("http://example.invalid/", "/../fixture", "/a%0d", "/a?x=1", "//foo", "/a\r\nB"):
            with self.assertRaises(ValueError):
                http.Source(queue.Protocol.HTTP, 12345, path, len(BODY), DIGEST, ETAG)
        for port in (80, 0, True, 65536):
            with self.assertRaises(ValueError):
                http.Source(queue.Protocol.HTTP, port, "/a", len(BODY), DIGEST, ETAG)
        with self.assertRaises(ValueError):
            http.Policy(DIGEST, http.MAX_FIXTURE+1, 3)
        with self.assertRaises(ValueError):
            http.Source(queue.Protocol.HTTP, 12345, "/a", len(BODY), DIGEST, 'W/"x"')

    @unittest.skipUnless(shutil.which("openssl"), "OpenSSL CLI required for ephemeral TLS fixture")
    def test_https_real_trust_anchor_and_hostname_validation(self):
        # The native validation sandbox deliberately has a synthetic /etc.
        # Preserve the real CA and hostname checks without relying on the
        # host OpenSSL configuration or mounting host trust material.
        config = self.root / "openssl.cnf"
        config.write_text(
            "[req]\n"
            "distinguished_name = dn\n"
            "x509_extensions = v3_ca\n"
            "[dn]\n"
            "[v3_ca]\n"
            "subjectKeyIdentifier = hash\n"
            "authorityKeyIdentifier = keyid:always,issuer\n"
            "basicConstraints = critical,CA:true\n",
            encoding="ascii",
        )
        pem_path = self.root / "cert.pem"
        key_path = self.root / "key.pem"
        subprocess.run(["openssl", "req", "-config", str(config), "-x509", "-newkey", "rsa:2048",
            "-nodes", "-days", "2", "-subj", "/CN=127.0.0.1",
            "-addext", "subjectAltName=IP:127.0.0.1",
            "-keyout", str(key_path), "-out", str(pem_path)],
            check=True, stdout=subprocess.DEVNULL, timeout=15)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(pem_path, key_path)
        pem = pem_path.read_text("ascii")
        with fixture_server(response(), tls) as (port, accepted, _):
            job = self.setup_job(port, scheme=queue.Protocol.HTTPS, pem=pem)
            with self.assertRaises(PermissionError):
                self.fetch(job, ca_pem=pem+"\n")
            self.assertFalse(accepted.wait(.1))
            self.assertEqual(self.fetch(job, ca_pem=pem).data, BODY)
        # A CA trusted by policy does not override hostname/IP validation.
        wrong = self.root / "wrong.pem"
        wrong_key = self.root / "wrong.key"
        subprocess.run(["openssl", "req", "-config", str(config), "-x509", "-newkey", "rsa:2048",
            "-nodes", "-days", "2", "-subj", "/CN=wrong.invalid",
            "-addext", "subjectAltName=DNS:wrong.invalid",
            "-keyout", str(wrong_key), "-out", str(wrong)],
            check=True, stdout=subprocess.DEVNULL, timeout=15)
        wrong_tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        wrong_tls.load_cert_chain(wrong, wrong_key)
        wrong_pem = wrong.read_text("ascii")
        with fixture_server(response(), wrong_tls) as (port, _, requests):
            job = self.setup_job(port, scheme=queue.Protocol.HTTPS, pem=wrong_pem)
            with self.assertRaises(ssl.SSLCertVerificationError):
                self.fetch(job, ca_pem=wrong_pem)
            self.assertEqual(requests, [])
        # Correct IP certificate but untrusted issuer rejected.
        with fixture_server(response(), tls) as (port, _, requests):
            job = self.setup_job(port, scheme=queue.Protocol.HTTPS, pem=wrong_pem)
            with self.assertRaises(ssl.SSLCertVerificationError):
                self.fetch(job, ca_pem=wrong_pem)
            self.assertEqual(requests, [])


if __name__ == "__main__":
    unittest.main()
