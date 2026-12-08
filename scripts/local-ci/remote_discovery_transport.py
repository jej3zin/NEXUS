"""Importable spawn-safe transport for explicitly authorized remote metadata discovery."""
import http.client
import json
import os
import re
import resource
import ssl

import monitor
from nexus.local_update_status import _unique_object, _reject_constant

HOST = "api.github.com"
REPO = "/repos/jej3zin/NEXUS"
REF = REPO + "/git/ref/heads/master"
MAX_BODY = 1024 * 1024


def request_json(path):
    # No redirects, proxy, arbitrary host, cookies or inherited credentials.
    if path != REF and not re.fullmatch(re.escape(REPO) + r"/compare/[0-9a-f]{40}\.\.\.[0-9a-f]{40}\?per_page=1", path):
        raise ValueError("Unapproved remote request path")
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.load_default_certs()
    connection = http.client.HTTPSConnection(HOST, timeout=5, context=context)
    try:
        connection.request("GET", path, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "NEXUS-Local-CI",
            "X-GitHub-Api-Version": "2022-11-28",
            "Accept-Encoding": "identity",
        })
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError("Remote metadata unavailable")
        raw = response.read(MAX_BODY + 1)
        if len(raw) > MAX_BODY:
            raise ValueError("Remote response exceeds budget")
        result = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(result, dict):
            raise ValueError("Invalid remote response")
        return result
    finally:
        connection.close()


def remote_identity(base, *, read=None):
    if not isinstance(base, str) or not monitor.SHA.fullmatch(base):
        raise ValueError("Exact base identity required")
    read = request_json if read is None else read
    ref = read(REF)
    obj = ref.get("object")
    if ref.get("ref") != "refs/heads/master" or not isinstance(obj, dict) or obj.get("type") != "commit":
        raise ValueError("Invalid official ref metadata")
    head = obj.get("sha")
    if not isinstance(head, str) or not monitor.SHA.fullmatch(head):
        raise ValueError("Invalid remote commit")
    if head != base:
        comparison = read(REPO + "/compare/" + base + "..." + head + "?per_page=1")
        if (comparison.get("status") != "ahead"
                or comparison.get("base_commit", {}).get("sha") != base
                or comparison.get("merge_base_commit", {}).get("sha") != base
                or type(comparison.get("ahead_by")) is not int or comparison["ahead_by"] < 1
                or type(comparison.get("behind_by")) is not int or comparison["behind_by"] != 0):
            raise ValueError("Remote candidate ancestry not established")
    return head


def worker(connection, base):
    try:
        for name in ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE"):
            os.environ.pop(name, None)
        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024**2, 256 * 1024**2))
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
        connection.send(("ok", remote_identity(base)))
    except Exception:
        # No raw server messages, URLs containing user data, or credentials.
        connection.send(("blocked", None))
    finally:
        connection.close()

