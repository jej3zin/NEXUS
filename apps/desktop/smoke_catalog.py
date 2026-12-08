"""Bounded loopback-only HTTP catalog for native smoke tests (not runtime)."""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
from threading import Thread


@contextmanager
def synthetic_catalog(data):
    """A loopback-only catalog fixture, never a claim of real inference."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/v1/models":
                self.send_error(404)
                return
            payload=json.dumps({"data":[{"id":"smoke-llama"},{"id":"smoke-localai"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self,*args):
            pass

    class CatalogServer(HTTPServer):
        # Requests are tiny and loopback-only. Avoid allocating a new thread
        # for each request under the native smoke's bounded cgroup.
        def get_request(self):
            connection, address = super().get_request()
            connection.settimeout(3)
            return connection, address

    with CatalogServer(("127.0.0.1",0),Handler) as server:
        root=Path(data)/"nexus/foundation"
        root.mkdir(parents=True,mode=0o700)
        for provider,name,digest in (("llamacpp","smoke-llama","a"*64),("localai","smoke-localai","b"*64)):
            path=root/("model-"+provider+"-identities.json")
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,"w") as stream:
                json.dump({"port":server.server_port,"models":{name:digest}},stream)
        thread=Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            yield
        finally:
            server.shutdown()
            thread.join(timeout=5)
            if thread.is_alive():
                raise RuntimeError("Synthetic catalog fixture did not stop")
