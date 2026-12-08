#!/usr/bin/env python3
"""Stage an explicitly reviewed local release without activating it.

The operator must independently establish artifact provenance. An acceptance
report proves neither that these bytes came from that build nor that code
review/security/backup gates passed. No automatic authorization is issued.
"""
import argparse
import hashlib
import hmac
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

from managed_services import lifecycle_lock, private
from release_integrity import tree_digest, verify_release

MAX_REPORT = 128 * 1024
MAX_EVIDENCE_DEPTH = 32
COMPONENTS = (
    "runtime/python/bin/python3.12",
    "apps/desktop/src-tauri/target/release/nexus-desktop",
)


def _hex(value, length):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{" + str(length) + "}", value):
        raise ValueError("Invalid pinned digest or commit")
    return value


def strict_evidence_json(raw):
    """Reject ambiguous evidence even when its raw bytes are explicitly pinned."""
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate evidence key")
            result[key] = value
        return result

    def nonfinite(_):
        raise ValueError("Nonfinite evidence value")

    try:
        # A runtime recursion limit is not a data contract. Bound nesting
        # before decoding, without counting brackets in JSON strings.
        source = raw.decode("utf-8") if isinstance(raw, bytes) else raw
        depth = 0
        quoted = False
        escaped = False
        for char in source:
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char in "[{":
                depth += 1
                if depth > MAX_EVIDENCE_DEPTH:
                    raise ValueError("Evidence nesting exceeds limit")
            elif char in "]}":
                depth -= 1
                if depth < 0:
                    raise ValueError("Invalid evidence structure")
        def finite_float(value):
            number = float(value)
            if not math.isfinite(number):
                raise ValueError("Nonfinite evidence value")
            return number

        return json.loads(source, object_pairs_hook=unique,
                          parse_constant=nonfinite, parse_float=finite_float)
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid or ambiguous evidence JSON") from error


def _read_private(path, maximum):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_mode & 0o077 or info.st_nlink != 1
                or info.st_size > maximum):
            raise PermissionError("Unsafe evidence file")
        raw = stream.read(maximum + 1)
        after = os.fstat(stream.fileno())
        current = Path(path).lstat()
        if (len(raw) != info.st_size or len(raw) > maximum
                or (info.st_mtime_ns, info.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns)
                or (after.st_dev, after.st_ino, after.st_mtime_ns, after.st_ctime_ns)
                   != (current.st_dev, current.st_ino, current.st_mtime_ns, current.st_ctime_ns)):
            raise ValueError("Evidence changed during read")
        return raw


def _checks():
    spec = importlib.util.spec_from_file_location(
        "trusted_validation_plan", Path(__file__).with_name("validation-plan.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [{"name": name, "argv": list(argv), "exit_code": 0}
            for name, _, argv in module.CHECKS]


def verify_report(path, *, base, head, report_sha256, executor_sha256, seed_sha256, artifact_sha256):
    for sha in (base, head):
        _hex(sha, 40)
    if base == head:
        raise ValueError("Candidate must differ from base")
    for digest in (report_sha256, executor_sha256, seed_sha256, artifact_sha256):
        _hex(digest, 64)
    raw = _read_private(path, MAX_REPORT)
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), report_sha256):
        raise PermissionError("Validation report digest mismatch")
    doc = strict_evidence_json(raw)
    if not isinstance(doc, dict):
        raise ValueError("Invalid validation report")
    preflight = doc.get("preflight")
    if not isinstance(preflight, dict):
        raise ValueError("Missing preflight")
    results = doc.get("results")
    graphics = preflight.get("graphics")
    seed = preflight.get("dependency_seed")
    artifact = doc.get("artifact")
    if (doc.get("base_sha") != base or doc.get("head_sha") != head
            or doc.get("executor_sha256") != executor_sha256
            or doc.get("state") != "checks_completed"
            or doc.get("integration_allowed") is not False
            or doc.get("export_error") is not None
            or not isinstance(results, list) or results != _checks()
            or any(type(item["exit_code"]) is not int for item in results)
            or preflight.get("ready") is not True or preflight.get("missing") != []
            or not isinstance(graphics, dict) or graphics.get("ready") is not True
            or type(graphics.get("returncode")) is not int or graphics["returncode"] != 0
            or not isinstance(seed, dict) or seed.get("sha256") != seed_sha256
            or not isinstance(artifact, dict) or artifact.get("format") != "nexus-local-release-v1"
            or artifact.get("packaged_health") is not True or artifact.get("sha256") != artifact_sha256
            or not isinstance(artifact.get("name"), str)
            or re.fullmatch(head + r"-[0-9a-f]{32}", artifact["name"]) is None):
        raise PermissionError("Acceptance evidence incomplete or mismatched")
    return {"base_sha": base, "head_sha": head, "report_sha256": report_sha256,
            "executor_sha256": executor_sha256, "seed_sha256": seed_sha256}


def _sync(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _write(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    _sync(path.parent)


def _sync_tree(root):
    # Only called after verifying the independent regular-file tree.
    for directory, _, files in os.walk(root, topdown=False, followlinks=False):
        for name in files:
            fd = os.open(Path(directory) / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        _sync(Path(directory))


def stage_release(root, source, report, *, base, head, artifact_sha256,
                  report_sha256, executor_sha256, seed_sha256, confirmed=False):
    if confirmed is not True or os.getuid() == 0:
        raise PermissionError("Explicit normal-user review required")
    root = private(Path(root).absolute(), True)
    source = private(Path(source).absolute(), True)
    if root.name != "managed" or root.resolve() != root or source.resolve() != source:
        raise ValueError("Canonical private directories required")
    if source.is_relative_to(root) or root.is_relative_to(source):
        raise ValueError("Artifact source must be independent of managed root")
    _hex(artifact_sha256, 64)
    evidence = verify_report(Path(report), base=base, head=head,
                             report_sha256=report_sha256, executor_sha256=executor_sha256,
                             seed_sha256=seed_sha256, artifact_sha256=artifact_sha256)
    with lifecycle_lock(root):
        if os.path.lexists(root / "pending-install.json"):
            raise RuntimeError("Installation recovery required")
        for name in ("releases", "approvals"):
            path = root / name
            path.mkdir(mode=0o700, exist_ok=True)
            private(path, True)
        releases, approvals = root / "releases", root / "approvals"
        target = releases / head
        digest_file = approvals / (head + ".sha256")
        receipt = approvals / (head + ".json")
        if any(os.path.lexists(path) for path in (target, digest_file, receipt)):
            raise FileExistsError("Release or approval already staged")
        if os.path.lexists(source / "approved-release"):
            raise ValueError("Source must not contain an approval marker")
        verify_release(source, artifact_sha256)
        if _read_private(source / "release-format", 64) != b"nexus-local-release-v1\n":
            raise ValueError("Unsupported release format")
        for component in COMPONENTS:
            executable = source / component
            if not executable.is_file() or not executable.stat().st_mode & stat.S_IXUSR:
                raise ValueError("Missing executable: " + component)
        if not (source / "apps/backend/nexus/main.py").is_file():
            raise ValueError("Missing backend source")
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=releases) as temp:
            copied = Path(temp) / "release"
            shutil.copytree(source, copied, symlinks=True)
            verify_release(copied, artifact_sha256)
            verify_release(source, artifact_sha256)
            _write(copied / "approved-release", (head + "\n").encode("ascii"))
            digest = tree_digest(copied)
            _sync_tree(copied)
            # All cooperating writers hold install.lock. A crash before the
            # external digest is published leaves an unapproved orphan.
            os.rename(copied, target)
            _sync(releases)
        record = dict(evidence, artifact_sha256=artifact_sha256, release_sha256=digest,
                      review="explicit_local_operator", activation_allowed=False)
        _write(receipt, (json.dumps(record, sort_keys=True) + "\n").encode("utf-8"))
        _write(digest_file, (digest + "\n").encode("ascii"))
        _sync(root)
        return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("base", "head", "artifact-sha256", "report-sha256",
                 "executor-sha256", "seed-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--confirm-reviewed-artifact", action="store_true")
    args = parser.parse_args()
    values = vars(args)
    values["confirmed"] = values.pop("confirm_reviewed_artifact")
    print(json.dumps(stage_release(**values), indent=2))


if __name__ == "__main__":
    main()
