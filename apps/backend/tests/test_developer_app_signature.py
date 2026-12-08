"""Pinned signed preview: simulated contracts and real isolated GPG/Pacman gate."""
import gzip
import io
import os
from pathlib import Path
import subprocess
import tarfile

import pytest

from nexus import developer_app_signature as signed
from nexus.developer_patch import digest
from nexus.guardian import Policy
from nexus.guardian_storage import open_guardian
from test_developer_access import profile
from test_developer_app_plan import local_db

FILE = "newfixture-1-1-x86_64.pkg.tar.gz"
RAW = b"fixture package"
KEY = b"fixture public key"
SIG = b"fixture signature"
FPR = "A" * 40
OTHER = "B" * 40
LISTING = f"pub:-:255:22:1234:1:2::-:::scSC:\nfpr:::::::::{FPR}:\n"
VALID = f"[GNUPG:] VALIDSIG {FPR} 2026-12-06 1 0 4 0 22 10 00 {FPR}\n[GNUPG:] TRUST_ULTIMATE 0 pgp\n"


@pytest.fixture
def worker(profile):
    root, _, owner, _ = profile
    guardian = open_guardian(owner.path.parent, Policy(
        allowed=frozenset({"developer.execute"}),
        approval_required=frozenset({signed.ACTION})))
    return root, owner, guardian


def invoke(worker, *, confirm=lambda scope: True, **kwargs):
    args = {"signature": SIG, "signature_sha": digest(SIG),
            "public_key": KEY, "key_sha": digest(KEY), "fingerprint": FPR,
            "confirm": confirm}
    args.update(kwargs)
    return signed.plan_signed_install(worker[0], worker[2], FILE,
                                      digest(RAW), **args)


@pytest.fixture
def query(worker, monkeypatch):
    calls = []
    monkeypatch.setattr(signed, "database_source", lambda: (1, 2, 3, 4))
    monkeypatch.setattr(signed, "cache_input", lambda *a: RAW)
    def execute(command, parent, check, deadline, *, artifact=False):
        check()
        calls.append(command)
        assert not artifact and "--unshare-all" in command and "--clearenv" in command
        assert "--fsize=1048576" in command
        if "/usr/bin/gpg" in command:
            assert "--no-auto-key-retrieve" in command
            assert command[command.index("--homedir") + 1] == "/out"
            stage = Path(command[command.index("/workspace") - 1])
            if "--verify" in command:
                assert (stage / FILE).read_bytes() == RAW
                assert (stage / (FILE + ".sig")).read_bytes() == SIG
                return {"exit_code": 0, "log": VALID}
            if "--dry-run" in command or "--list-keys" in command:
                return {"exit_code": 0, "log": LISTING}
            if "--import-ownertrust" in command:
                assert (stage / "ownertrust").read_bytes() == (FPR + ":6:\n").encode()
            return {"exit_code": 0, "log": ""}
        if command[-1] == "-Q":
            return {"exit_code": 0, "log": "glibc 2.42-1\n"}
        assert "-U" in command and "--print" in command
        assert command[command.index("--gpgdir") + 1] == "/trust"
        stage = Path(command[command.index("/package") - 1])
        assert (stage / "pacman.conf").read_bytes() == signed.CONFIG
        assert b"LocalFileSigLevel = Required TrustedOnly" in signed.CONFIG
        assert command[-1] == "/package/" + FILE
        return {"exit_code": 0, "log": "newfixture 1-1\n"}
    monkeypatch.setattr(signed, "_execute_command", execute)
    return calls


def test_signed_preview_binds_all_inputs_and_never_authorizes_install(worker, query):
    scopes = []
    result = invoke(worker, confirm=lambda scope: scopes.append(scope) or True)
    assert result["signature_verified"] is True
    assert result["approved_primary_fingerprint"] == result["signer_fingerprint"] == FPR
    assert result["trust"] == "explicit-pinned-key"
    assert result["packages"] == [{"name": "newfixture", "version": "1-1",
                                   "installed_version": None}]
    assert result["transaction_executed"] is False and result["authorization_to_execute"] is False
    assert scopes == [f"apps-signed-plan:{FILE}:{digest(RAW)}:{digest(SIG)}:{digest(KEY)}:{FPR}:print-only"]
    assert len(query) == 7 and not worker[2].approvals
    assert not list(worker[0].parents[3].glob(".developer-signed-plan-*"))


@pytest.mark.parametrize("kwargs", [{"signature": b""}, {"signature": b"changed"},
                                   {"public_key": b"changed"}, {"fingerprint": "BAD"},
                                   {"signature_sha": "invalid"}, {"key_sha": "0"*64}])
def test_invalid_trust_never_confirms(worker, query, kwargs):
    with pytest.raises((ValueError, PermissionError)):
        invoke(worker, confirm=lambda scope: pytest.fail("invalid trust"), **kwargs)
    assert not query


def test_refused_confirmation_never_imports_key(worker, query):
    with pytest.raises(PermissionError, match="confirmation"):
        invoke(worker, confirm=lambda scope: False)
    assert not query


@pytest.mark.parametrize("listing", [LISTING.replace(FPR, OTHER), LISTING + LISTING,
                                     LISTING.replace("pub:", "sec:"), ""])
def test_key_preview_must_contain_only_approved_public_key(worker, query, monkeypatch, listing):
    real = signed._execute_command
    def wrong(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "--dry-run" in command:
            result["log"] = listing
        return result
    monkeypatch.setattr(signed, "_execute_command", wrong)
    with pytest.raises(PermissionError):
        invoke(worker)
    assert len(query) == 1


@pytest.mark.parametrize("log", [VALID.replace(FPR, OTHER), VALID + VALID,
                                VALID.replace("TRUST_ULTIMATE", "TRUST_UNDEFINED"),
                                VALID.replace("22 10 00", "22 2 00"),
                                VALID.replace("22 10 00", "22 10 01"),
                                VALID + "[GNUPG:] REVKEYSIG 123 revoked\n", ""])
def test_signature_status_fails_closed(log):
    with pytest.raises(PermissionError):
        signed.verified_signer(log, FPR)


def test_revocation_after_signature_denies_pacman_preview(worker, query, monkeypatch):
    real = signed._execute_command
    def revoke(command, *args, **kwargs):
        result = real(command, *args, **kwargs)
        if "--verify" in command:
            worker[1].set_stopped(True)
        return result
    monkeypatch.setattr(signed, "_execute_command", revoke)
    with pytest.raises(PermissionError):
        invoke(worker)
    assert len(query) == 5


def test_changed_cache_invalidates_signed_plan(worker, query, monkeypatch):
    values = iter([RAW, b"changed"])
    monkeypatch.setattr(signed, "cache_input", lambda *a: next(values))
    with pytest.raises(PermissionError, match="inputs changed"):
        invoke(worker)


@pytest.fixture
def signed_fixture(tmp_path):
    """Generate only a disposable test key, never access the user's keyring."""
    home = tmp_path / "fixture-gnupg"
    home.mkdir(mode=0o700)
    command = ["/usr/bin/gpg", "--no-options", "--batch", "--no-tty",
               "--homedir", str(home), "--pinentry-mode", "loopback", "--passphrase", ""]
    def gpg(*args):
        return subprocess.run([*command, *args], check=True, capture_output=True,
                              timeout=20, stdin=subprocess.DEVNULL, umask=0o077).stdout
    try:
        gpg("--quick-generate-key", "NEXUS Test <fixture@example.invalid>", "ed25519", "sign", "1d")
        fingerprint, = signed.primary_fingerprints(gpg("--with-colons", "--list-keys").decode())
        public_key = gpg("--export", fingerprint)
        metadata = (b"pkgname = newfixture\npkgbase = newfixture\npkgver = 1-1\n"
                    b"pkgdesc = Synthetic fixture\narch = x86_64\nsize = 1\n"
                    b"builddate = 0\npackager = test\nxdata = pkgtype=pkg\ndepend = glibc\n")
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w") as tar:
            entry = tarfile.TarInfo(".PKGINFO")
            entry.size = len(metadata)
            tar.addfile(entry, io.BytesIO(metadata))
        raw = gzip.compress(buffer.getvalue(), mtime=0)
        package = tmp_path / FILE
        package.write_bytes(raw)
        gpg("--local-user", fingerprint, "--detach-sign", "--output",
            str(package) + ".sig", str(package))
        signature = Path(str(package) + ".sig").read_bytes()
        yield raw, public_key, fingerprint, signature
    finally:
        subprocess.run(["/usr/bin/gpgconf", "--homedir", str(home), "--kill", "all"],
                       capture_output=True, timeout=10)


@pytest.mark.skipif(os.environ.get("NEXUS_TEST_NATIVE_DEVELOPER") != "1",
                    reason="Explicit real signed Pacman preview gate required")
@pytest.mark.parametrize("case", ["valid", "wrong-key", "changed-package"])
def test_real_signed_pacman_preview(worker, tmp_path, monkeypatch, signed_fixture, case):
    database = local_db(tmp_path, monkeypatch)
    before = {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    monkeypatch.setattr(signed, "database_source", lambda: (1, 2, 3, 4))
    raw, public_key, fingerprint, signature = signed_fixture
    if case == "wrong-key":
        fingerprint = "0"*40
    elif case == "changed-package":
        raw += b"tampered"
    monkeypatch.setattr(signed, "cache_input", lambda *a: raw)
    def run():
        return signed.plan_signed_install(worker[0], worker[2], FILE, digest(raw),
                    signature=signature, signature_sha=digest(signature),
                    public_key=public_key, key_sha=digest(public_key),
                    fingerprint=fingerprint, confirm=lambda scope: True)
    if case == "valid":
        result = run()
        assert result["signature_verified"] is True
        assert result["packages"] == [{"name": "newfixture", "version": "1-1",
                                       "installed_version": None}]
        assert result["authorization_to_execute"] is False
    else:
        with pytest.raises((ValueError, PermissionError)):
            run()
    assert before == {p.relative_to(database): p.read_bytes() for p in database.rglob("*") if p.is_file()}
    assert not (database / "db.lck").exists()
    assert not list(worker[0].parents[3].glob(".developer-signed-plan-*"))
    print(f"NATIVE DEVELOPER SIGNED PREVIEW {case.upper()}: PASS", flush=True)


@pytest.mark.parametrize("replacement", ["deny", "allow"])
@pytest.mark.parametrize("phase", ["entry", "after_grant"])
def test_operation_specific_policy_required(worker, query, monkeypatch, replacement, phase):
    guardian = worker[2]
    def revoke():
        allowed = {"developer.execute"}
        if replacement == "allow":
            allowed.add(signed.ACTION)
        guardian.policy = Policy(allowed=frozenset(allowed))
    if phase == "entry":
        revoke()
    else:
        require = guardian.require
        def changed(action, **kwargs):
            require(action, **kwargs)
            if action == signed.ACTION:
                revoke()
        monkeypatch.setattr(guardian, "require", changed)
    confirm = (lambda scope: pytest.fail("Confirmation without required policy")) if phase == "entry" else (lambda scope: True)
    with pytest.raises(PermissionError, match="approval policy changed"):
        invoke(worker, confirm=confirm)
    assert not query
