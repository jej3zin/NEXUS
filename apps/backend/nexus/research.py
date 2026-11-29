"""Bounded, read-only research of public GitHub files. Evidence is untrusted."""
import asyncio
import base64
import binascii
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import re
import sqlite3
from uuid import uuid4

from nexus.integration_transport import ExternalTransport

ORIGIN = "https://api.github.com"
MAX_BYTES = 24000
MAX_RECORDS = 100
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
FILE = re.compile(r"[A-Za-z0-9_.-]{1,120}\Z")
EXTENSIONS = {".md", ".rst", ".txt", ".py", ".rs", ".ts", ".tsx", ".js", ".json", ".toml", ".yaml", ".yml", ".go", ".c", ".cpp", ".h"}


def validate(owner, repo, commit, filename):
    if not NAME.fullmatch(owner) or not NAME.fullmatch(repo) or not SHA.fullmatch(commit):
        raise ValueError("Invalid repository or revision")
    parts = filename.split("/")
    if len(parts) > 4 or len(filename) > 120 or any(not FILE.fullmatch(p) or p in {".", ".."} for p in parts):
        raise ValueError("Invalid or overly deep file path")
    filename = parts[-1]
    if filename not in {"README", "LICENSE", "COPYING", "Makefile"} and (
        "." not in filename or "." + filename.rsplit(".", 1)[1].lower() not in EXTENSIONS
    ):
        raise ValueError("Unsupported file type")


def require_sha(value):
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise ValueError("Invalid Git object reference")
    return value


def decode_blob(blob, expected):
    if not isinstance(blob, dict) or blob.get("sha") != expected or blob.get("encoding") != "base64":
        raise ValueError("Unexpected blob")
    encoded = blob.get("content")
    size = blob.get("size")
    if not isinstance(encoded, str) or len(encoded) > 36000 or type(size) is not int or not 0 < size <= MAX_BYTES:
        raise ValueError("Evidence size limit")
    try:
        raw = base64.b64decode("".join(encoded.split()), validate=True)
        text = raw.decode("utf-8")
    except (ValueError, UnicodeError, binascii.Error) as error:
        raise ValueError("Evidence must be UTF-8 text") from error
    git_object = b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw
    if len(raw) != size or hashlib.sha1(git_object, usedforsecurity=False).hexdigest() != expected:
        raise ValueError("Blob integrity mismatch")
    if any(ord(c) < 32 and c not in "\n\r\t" for c in text) or "\x7f" in text:
        raise ValueError("Unsupported control characters")
    return text, hashlib.sha256(raw).hexdigest()


class ResearchStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS research_evidence (
                id TEXT PRIMARY KEY, repository TEXT NOT NULL, revision TEXT NOT NULL,
                filename TEXT NOT NULL, blob_sha TEXT NOT NULL, digest TEXT NOT NULL,
                license_reported TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
            )""")

    def connect(self):
        db = sqlite3.connect(self.path.absolute().as_uri() + "?mode=rw", uri=True)
        db.row_factory = sqlite3.Row
        return db

    def check_capacity(self):
        with closing(self.connect()) as db:
            if db.execute("SELECT count(*) FROM research_evidence").fetchone()[0] >= MAX_RECORDS:
                raise ValueError("Research storage limit")

    def save(self, repository, revision, filename, blob_sha, digest, license_reported, content):
        item = str(uuid4())
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT count(*) FROM research_evidence").fetchone()[0] >= MAX_RECORDS:
                raise ValueError("Research storage limit")
            db.execute("INSERT INTO research_evidence VALUES (?,?,?,?,?,?,?,?,?)",
                       (item, repository, revision, filename, blob_sha, digest, license_reported,
                        content, datetime.now(timezone.utc).isoformat()))
        return self.get(item)

    def get(self, item):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM research_evidence WHERE id=?", (item,)).fetchone()
            return dict(row) if row else None

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(
                "SELECT id,repository,revision,filename,blob_sha,digest,license_reported,created_at "
                "FROM research_evidence ORDER BY created_at DESC,id LIMIT ?", (MAX_RECORDS,))]

    def delete(self, item):
        with closing(self.connect()) as db, db:
            return db.execute("DELETE FROM research_evidence WHERE id=?", (item,)).rowcount == 1


class ResearchEngine:
    def __init__(self, store):
        self.store = store
        self.busy = asyncio.Lock()

    async def capture(self, guardian, owner, repo, commit, filename, *, confirmed, expected_epoch=None):
        validate(owner, repo, commit, filename)
        if confirmed is not True:
            raise PermissionError("Explicit confirmation required")
        if self.busy.locked():
            raise ValueError("Research already running")
        async with self.busy:
            self.store.check_capacity()
            with guardian.lock:
                guardian.require("research.capture")
                epoch = guardian.epoch
                if expected_epoch is not None and expected_epoch != epoch:
                    raise PermissionError("Research revoked")
            prefix = f"{ORIGIN}/repos/{owner}/{repo}"

            async def read(suffix=""):
                endpoint = prefix + suffix
                with guardian.lock:
                    guardian.require("research.capture")
                    if guardian.epoch != epoch:
                        raise PermissionError("Research revoked")
                    approval = guardian.approve("network.external", endpoint)
                result = await ExternalTransport(endpoint).request(guardian, approval)
                if not isinstance(result, dict):
                    raise ValueError("Invalid GitHub response")
                return result

            async with asyncio.timeout(75):
                metadata = await read()
                full_name = metadata.get("full_name")
                if (metadata.get("private") is not False or metadata.get("visibility") != "public"
                    or not isinstance(full_name, str) or full_name.lower() != f"{owner}/{repo}".lower()):
                    raise ValueError("Only explicitly public repositories are supported")
                license_info = metadata.get("license")
                license_reported = license_info.get("spdx_id") if isinstance(license_info, dict) else None
                if not isinstance(license_reported, str) or not re.fullmatch(r"[A-Za-z0-9.+-]{1,100}", license_reported):
                    license_reported = "UNKNOWN"
                revision = await read("/git/commits/" + commit)
                if revision.get("sha") != commit or not isinstance(revision.get("tree"), dict):
                    raise ValueError("Revision mismatch")
                tree_sha = require_sha(revision["tree"].get("sha"))
                parts = filename.split("/")
                for index, part in enumerate(parts):
                    tree = await read("/git/trees/" + tree_sha)
                    if tree.get("sha") != tree_sha or tree.get("truncated") is not False or not isinstance(tree.get("tree"), list):
                        raise ValueError("Incomplete or invalid tree")
                    matches = [entry for entry in tree["tree"] if isinstance(entry, dict) and entry.get("path") == part]
                    if len(matches) != 1:
                        raise ValueError("File not found or ambiguous")
                    entry = matches[0]
                    if index < len(parts) - 1:
                        if entry.get("type") != "tree" or entry.get("mode") != "040000":
                            raise ValueError("Only regular directories are supported")
                        tree_sha = require_sha(entry.get("sha"))
                if entry.get("type") != "blob" or entry.get("mode") not in {"100644", "100755"} or type(entry.get("size")) is not int or not 0 < entry["size"] <= MAX_BYTES:
                    raise ValueError("Only bounded regular files are supported")
                blob_sha = require_sha(entry.get("sha"))
                blob = await read("/git/blobs/" + blob_sha)
                if blob.get("size") != entry["size"]:
                    raise ValueError("Tree and blob size mismatch")
                content, digest = decode_blob(blob, blob_sha)
                with guardian.lock:
                    guardian.require("research.capture")
                    if guardian.epoch != epoch:
                        raise PermissionError("Research revoked")
                    return self.store.save(full_name, commit, filename, blob_sha, digest, license_reported, content)

    def propose(self, guardian, learning, evidence_id, summary):
        # Human-supplied summary, never a prompt assembled from remote evidence.
        if not summary.strip() or len(summary) > 14000:
            raise ValueError("Invalid summary")
        with guardian.lock:
            guardian.require("research.read")
            guardian.require("learning.write")
            evidence = self.store.get(evidence_id)
            if evidence is None:
                raise KeyError(evidence_id)
            source = evidence_source(evidence)
            content = (f"Proposta de conhecimento (revisão obrigatória)\nFonte: {source}\n"
                       f"SHA-256: {evidence['digest']}\nLicença informada pela fonte: {evidence['license_reported']} (não verificada)\n"
                       f"Resumo fornecido pelo usuário:\n{summary}")
            return learning.propose("knowledge", content, source, 0.0)

# Closed catalog. No user/model-supplied URL, redirect, proxy, browser JS or credentials.
DOCUMENTS = {
    "rfc2119": ("https://www.rfc-editor.org/rfc/rfc2119.txt", "rfc2119.txt"),
    "rfc8174": ("https://www.rfc-editor.org/rfc/rfc8174.txt", "rfc8174.txt"),
    "pep20": ("https://peps.python.org/pep-0020/", "pep20.html"),
}


def evidence_source(evidence):
    if evidence["repository"] in {url for url, _ in DOCUMENTS.values()}:
        return evidence["repository"]
    return f"https://github.com/{evidence['repository']}/blob/{evidence['revision']}/{evidence['filename']}"


async def capture_document(engine, guardian, key, *, confirmed):
    if key not in DOCUMENTS:
        raise ValueError("Unknown documentation source")
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    if engine.busy.locked():
        raise ValueError("Research already running")
    url, filename = DOCUMENTS[key]
    async with engine.busy:
        engine.store.check_capacity()
        with guardian.lock:
            guardian.require("research.capture")
            epoch = guardian.epoch
            approval = guardian.approve("network.external", url)
        raw = await ExternalTransport(url).request(guardian, approval, text_response=True)
        if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
            raise ValueError("Documentation size limit")
        content = raw.decode("utf-8")
        if any(ord(c) < 32 and c not in "\n\r\t\f" for c in content) or "\x7f" in content:
            raise ValueError("Unsupported control characters")
        digest = hashlib.sha256(raw).hexdigest()
        with guardian.lock:
            guardian.require("research.capture")
            if guardian.epoch != epoch:
                raise PermissionError("Research revoked")
            return engine.store.save(url, digest, filename, "", digest, "UNKNOWN", content)


def plan_files(owner, repo, commit, files):
    if not 1 <= len(files) <= 3 or len(set(files)) != len(files):
        raise ValueError("Choose one to three distinct files")
    for filename in files:
        validate(owner, repo, commit, filename)
    ordered = sorted(files, key=lambda p: (not p.rsplit("/", 1)[-1].upper().startswith(("README", "LICENSE", "COPYING")), p))
    return {"owner": owner, "repo": repo, "commit": commit, "files": ordered,
            "max_requests": sum(3 + len(p.split("/")) for p in ordered),
            "requires_confirmation": True}


async def execute_plan(engine, guardian, owner, repo, commit, files, *, confirmed):
    plan = plan_files(owner, repo, commit, files)
    if confirmed is not True:
        raise PermissionError("Explicit confirmation required")
    with guardian.lock:
        guardian.require("research.capture")
        epoch = guardian.epoch
    completed = []
    # Fail closed; completed evidence persists, no implicit retry or expansion.
    async with asyncio.timeout(120):
        for filename in plan["files"]:
            value = await engine.capture(guardian, owner, repo, commit, filename,
                                         confirmed=True, expected_epoch=epoch)
            completed.append(value["id"])
    return {"evidence_ids": completed, "state": "completed"}
