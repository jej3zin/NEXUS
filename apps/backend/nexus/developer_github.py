"""Optional anonymous GitHub import; remote records are untrusted drafts."""
import asyncio
import hashlib
import json
import re

from nexus.integration_transport import ExternalTransport

ORIGIN = "https://api.github.com"
NAME = r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}"
KINDS = {"issue": "issues", "review": "pulls", "release": "releases"}


def parse_reference(value):
    match = re.fullmatch(r"(" + NAME + r")/(" + NAME + r"):(issue|review|release):([1-9][0-9]{0,14})", value)
    if not match:
        raise ValueError("Expected owner/repo:issue|review|release:number")
    owner, repo, kind, number = match.groups()
    if repo.endswith("."):
        raise ValueError("Invalid repository name")
    return owner.lower(), repo.lower(), kind, int(number)


def endpoint_for(reference):
    owner, repo, kind, number = parse_reference(reference)
    return f"{ORIGIN}/repos/{owner}/{repo}/{KINDS[kind]}/{number}"


def normalize_record(reference, payload):
    owner, repo, kind, number = parse_reference(reference)
    endpoint = endpoint_for(reference)
    if not isinstance(payload, dict):
        raise ValueError("Invalid GitHub response")
    remote_url = payload.get("url")
    if not isinstance(remote_url, str) or remote_url.lower() != endpoint:
        raise ValueError("GitHub record identity mismatch")
    if kind == "issue" and "pull_request" in payload:
        raise ValueError("Use review for a pull request")
    remote_number = payload.get("id" if kind == "release" else "number")
    if type(remote_number) is not int or remote_number != number:
        raise ValueError("GitHub record number mismatch")
    title = payload.get("name" if kind == "release" else "title")
    if kind == "release" and not title:
        title = payload.get("tag_name")
    body = payload.get("body")
    if body is None:
        body = ""
    if not isinstance(title, str) or not title.strip() or len(title) > 200:
        raise ValueError("Invalid remote title")
    if not isinstance(body, str) or len(body) > 15000:
        raise ValueError("Remote body exceeds local limit")
    if any(ord(ch) < 32 and ch not in "\n\r\t" or ord(ch) == 127 for ch in title + body):
        raise ValueError("Unsupported control characters")
    # Remote approval/merged/closed flags and executable instructions never confer authority.
    source = f"github:{owner}/{repo}:{kind}:{number}"
    text = f"External snapshot (untrusted; imported as draft)\nSource: {endpoint}\n\n{body}"
    record = {"source": source, "kind": kind, "title": title, "body": text}
    digest = hashlib.sha256(json.dumps(record, ensure_ascii=True, sort_keys=True,
                                      separators=(",", ":")).encode()).hexdigest()
    return {**record, "sha256": digest}


async def fetch_record(reference, guardian, check):
    endpoint = endpoint_for(reference)
    check()
    approval = guardian.approve("network.external", endpoint)
    check()
    # Anonymous HTTPS only. No remote writes, tokens, redirects or arbitrary URLs.
    task = asyncio.create_task(ExternalTransport(endpoint).request(guardian, approval))
    try:
        while True:
            check()
            done, _ = await asyncio.wait({task}, timeout=0.1)
            if done:
                check()
                return normalize_record(reference, task.result())
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
