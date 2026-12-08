"""Signed offline installation preview using a disposable, explicitly pinned key.

This is a human-controlled trust decision, not automatic distribution trust.
No key is imported into the host, no system package transaction is executed.
"""
import json
import os
from pathlib import Path
import re
import tempfile
import time

from nexus.developer_access import managed_operation
from nexus.developer_app_plan import (cache_input, validate_request, parse_plan,
                                      database_source, inventory_command, parse_inventory)
from nexus.developer_build import compiler_boundary
from nexus.developer_patch import SHA, digest
from nexus.developer_sandbox import _execute_command
from nexus.guardian_storage import _canonical
from nexus.local_update_config import _read, _write

ACTION = "developer.apps.plan.signed"
FINGERPRINT = re.compile(r"[0-9A-F]{40}")
MAX_KEY = 256 * 1024
MAX_SIGNATURE = 64 * 1024
CONFIG = b"[options]\nArchitecture = auto\nSigLevel = Required TrustedOnly\nLocalFileSigLevel = Required TrustedOnly\n"
GPG = ("/usr/bin/gpg", "--no-options", "--batch", "--no-tty",
       "--no-auto-key-retrieve", "--homedir", "/out")


def validate_trust(public_key, key_sha, fingerprint, signature, signature_sha):
    if (not isinstance(public_key, bytes) or not 0 < len(public_key) <= MAX_KEY
            or not isinstance(signature, bytes) or not 0 < len(signature) <= MAX_SIGNATURE
            or not isinstance(key_sha, str) or not SHA.fullmatch(key_sha)
            or not isinstance(signature_sha, str) or not SHA.fullmatch(signature_sha)
            or not isinstance(fingerprint, str) or not FINGERPRINT.fullmatch(fingerprint)):
        raise ValueError("Invalid signature or pinned public key identity")
    if digest(public_key) != key_sha or digest(signature) != signature_sha:
        raise PermissionError("Signature or public key digest mismatch")


def primary_fingerprints(log):
    keys = []
    primary = False
    for line in log.splitlines():
        fields = line.split(":")
        if fields[0] in {"sec", "ssb"}:
            raise PermissionError("Secret key material is not accepted")
        if fields[0] == "pub":
            primary = True
        elif fields[0] == "sub":
            primary = False
        elif fields[0] == "fpr" and primary:
            if len(fields) <= 9 or not FINGERPRINT.fullmatch(fields[9]):
                raise ValueError("Invalid key fingerprint output")
            keys.append(fields[9])
            primary = False
    return keys


def verified_signer(log, expected):
    good = []
    trusted = False
    denied = {"BADSIG", "ERRSIG", "NO_PUBKEY", "EXPSIG", "EXPKEYSIG",
              "REVKEYSIG", "KEYEXPIRED", "SIGEXPIRED", "KEYREVOKED", "FAILURE"}
    for line in log.splitlines():
        if not line.startswith("[GNUPG:] "):
            continue
        fields = line[len("[GNUPG:] "):].split()
        if not fields:
            continue
        if fields[0] in denied:
            raise PermissionError("Signature verification rejected")
        if fields[0] == "TRUST_ULTIMATE":
            trusted = True
        if fields[0] == "VALIDSIG":
            # VALIDSIG fingerprint date timestamp expiration version reserved
            # pubkey-algo hash-algo class [primary-key-fingerprint].
            if (len(fields) not in (10, 11) or not FINGERPRINT.fullmatch(fields[1])
                    or fields[8] not in {"8", "9", "10", "11"} or fields[9] != "00"):
                raise PermissionError("Unsupported signature evidence")
            primary = fields[10] if len(fields) == 11 else fields[1]
            if primary != expected:
                raise PermissionError("Signature signer differs from approved key")
            good.append(fields[1])
    if len(good) != 1 or not trusted:
        raise PermissionError("Exactly one valid trusted binary signature required")
    return good[0]


def signed_command(target, package, trust):
    _canonical(package, True)
    _canonical(trust, True)
    if {p.name for p in package.iterdir()} != {target, target + ".sig", "pacman.conf"}:
        raise ValueError("Unexpected signed package staging contents")
    for name in (target, target + ".sig", "pacman.conf"):
        _canonical(package / name)
    command = inventory_command()
    pos = command.index("--chdir")
    command = (*command[:pos], "--ro-bind", str(package), "/package",
               "--bind", str(trust), "/trust", *command[pos:])
    pos = command.index("--config")
    command = (*command[:pos], "--config", "/package/pacman.conf",
               *command[pos + 2:-1], "--gpgdir", "/trust")
    return (*command, "-U", "--print", "--print-format", "%n %v",
            "--", "/package/" + target)


def verify_pinned_signature(package, keys, trust, target, fingerprint, execute):
    """Internal shared GPG sequence with disposable keyring and fixed commands."""
    boundary = compiler_boundary(keys, trust, artifact=False)
    preview = execute((*boundary, *GPG, "--with-colons", "--import-options",
                       "show-only", "--dry-run", "--import", "/workspace/public.key"))
    if primary_fingerprints(preview) != [fingerprint]:
        raise PermissionError("Public key differs from approved fingerprint")
    execute((*boundary, *GPG, "--import", "/workspace/public.key"))
    listing = execute((*boundary, *GPG, "--with-colons", "--list-keys"))
    if primary_fingerprints(listing) != [fingerprint]:
        raise PermissionError("Imported public key differs from approved fingerprint")
    # Only this disposable keyring receives ownertrust. No host trust
    # store, secret keys, agent socket or keyserver is mounted.
    execute((*boundary, *GPG, "--import-ownertrust", "/workspace/ownertrust"))
    verify_boundary = compiler_boundary(package, trust, artifact=False)
    verification = execute((*verify_boundary, *GPG, "--status-fd", "1", "--verify",
                            "/workspace/" + target + ".sig", "/workspace/" + target))
    signer = verified_signer(verification, fingerprint)
    return signer


def plan_signed_install(root, guardian, target, expected_sha, *, signature,
                        signature_sha, public_key, key_sha, fingerprint, confirm):
    """Trust only the exact human-approved public key and detached signature."""
    validate_request("install", target, expected_sha)
    validate_trust(public_key, key_sha, fingerprint, signature, signature_sha)
    root = Path(root)
    with managed_operation(root, guardian, approval_action=ACTION) as check:
        before = database_source()
        scope = (f"apps-signed-plan:{target}:{expected_sha}:{signature_sha}:"
                 f"{key_sha}:{fingerprint}:print-only")
        check()
        if confirm(scope) is not True:
            raise PermissionError("Explicit signed package plan confirmation required")
        check()
        if database_source() != before:
            raise PermissionError("System package database changed")
        token = guardian.approve(ACTION, scope)
        guardian.require(ACTION, scope=scope, approval=token)
        check()
        manager = root.parents[3]
        _canonical(manager, True)
        with tempfile.TemporaryDirectory(prefix=".developer-signed-plan-", dir=manager) as temp:
            temporary = Path(temp)
            package, keys, trust = (temporary / n for n in ("package", "keys", "trust"))
            for directory in (package, keys, trust):
                directory.mkdir(mode=0o700)
            raw = cache_input(target, expected_sha)
            _write(package, target, raw)
            _write(package, target + ".sig", signature)
            _write(package, "pacman.conf", CONFIG)
            _write(keys, "public.key", public_key)
            _write(keys, "ownertrust", (fingerprint + ":6:\n").encode("ascii"))
            deadline = time.monotonic() + 60

            def execute(command):
                check()
                result = _execute_command(command, temporary, check, deadline, artifact=False)
                check()
                if result["exit_code"]:
                    raise ValueError(f"Signed package preview refused (exit={result['exit_code']}, "
                                     f"output={result['log'][:1024]!r})")
                return result["log"]

            signer = verify_pinned_signature(package, keys, trust, target, fingerprint, execute)
            inventory = execute(inventory_command())
            installed = {row["name"]: row["version"] for row in parse_inventory(inventory)}
            query = execute(signed_command(target, package, trust))
            packages = parse_plan(query, "install", target)
            for row in packages:
                row["installed_version"] = installed.get(row["name"])
            if (database_source() != before or cache_input(target, expected_sha) != raw
                    or _read(package, target, 16*1024**2) != raw
                    or _read(package, target + ".sig", MAX_SIGNATURE) != signature
                    or _read(package, "pacman.conf", 4096) != CONFIG):
                raise PermissionError("Signed package plan inputs changed")
            evidence = {"version": 1, "provider": "pacman", "operation": "install",
                        "target": target, "package_sha256": expected_sha,
                        "signature_sha256": signature_sha, "public_key_sha256": key_sha,
                        "approved_primary_fingerprint": fingerprint, "signer_fingerprint": signer,
                        "trust": "explicit-pinned-key", "signature_verified": True,
                        "packages": packages, "inventory_sha256": digest(inventory.encode()),
                        "query_sha256": digest(query.encode()), "read_only": True,
                        "network": "disabled", "transaction_executed": False,
                        "authorization_to_execute": False}
            check()
            return {**evidence, "plan_sha256": digest(json.dumps(
                evidence, sort_keys=True, separators=(",", ":")).encode())}
