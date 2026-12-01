"""Encrypted local signing identity and independently tracked public key status."""
from base64 import b64decode, b64encode
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import fcntl
import json
import os
import re
from pathlib import Path
import stat
from tempfile import NamedTemporaryFile
from uuid import uuid4

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from nexus.spectral_key_protection import protect_key, unlock_key
from nexus.spectral_seal import DOMAIN, canonical_manifest, verify_seal
from nexus.spectral_trust import PublicBinding

MAX_HISTORY = 32
MAX_STATE = 32 * 1024
MAX_RECEIPTS = 1000
RECEIPT_NAME = re.compile(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{64}\.json")


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _public(key):
    return key.public_key().public_bytes_raw()


def _protect(key, passphrase):
    return b64encode(protect_key(key, passphrase)).decode("ascii")


def _unlock(state, passphrase):
    active = state["keys"][-1]
    key = unlock_key(
        b64decode(state["encrypted_key"], validate=True), passphrase,
        expected_fingerprint=active["fingerprint"],
    )
    if _public(key).hex() != active["public_key"]:
        raise ValueError("Identity key does not match public record")
    return key


def _entry(key):
    raw = _public(key)
    return {"fingerprint": sha256(raw).hexdigest(), "public_key": raw.hex(),
            "created_at": _now(), "status": "active", "changed_at": None}


class SealIdentity:
    def __init__(self, root: Path):
        self.root = root / "seal-identity"

    def _directory(self, create=False):
        if create:
            self.root.mkdir(mode=0o700, exist_ok=True)
        metadata = self.root.lstat()
        if not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
            raise OSError("Unsafe signing identity directory")

    def _read(self):
        try:
            self._directory()
            fd = os.open(self.root / "identity.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as handle:
            metadata = os.fstat(handle.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_uid != os.getuid() or metadata.st_mode & 0o077:
                raise OSError("Unsafe signing identity")
            raw = handle.read(MAX_STATE + 1)
        if len(raw) > MAX_STATE:
            raise ValueError("Oversized signing identity")
        state = json.loads(raw)
        if not isinstance(state, dict) or set(state) != {"instance_id", "encrypted_key", "keys"}:
            raise ValueError("Invalid signing identity")
        keys = state["keys"]
        if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_HISTORY:
            raise ValueError("Invalid signing key history")
        seen = set()
        for index, key in enumerate(keys):
            if not isinstance(key, dict) or key.get("status") not in {"active", "retired", "revoked"}:
                raise ValueError("Invalid signing key record")
            if key["status"] == "active" and index != len(keys) - 1:
                raise ValueError("Historical key cannot sign")
            binding = PublicBinding(key["fingerprint"], state["instance_id"], key["status"] == "revoked")
            public = bytes.fromhex(key["public_key"])
            if len(public) != 32 or sha256(public).hexdigest() != binding.key_sha256 or binding.key_sha256 in seen:
                raise ValueError("Invalid public key history")
            seen.add(binding.key_sha256)
        return state

    @contextmanager
    def _exclusive(self):
        self._directory(create=True)
        fd = os.open(self.root / "identity.lock", os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        with os.fdopen(fd, "wb") as lock:
            meta = os.fstat(lock.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_uid != os.getuid() or meta.st_mode & 0o077:
                raise OSError("Unsafe signing identity lock")
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def _write(self, state, destination=None):
        destination = destination if destination is not None else self.root / "identity.json"
        with NamedTemporaryFile(dir=destination.parent, delete=False) as handle:
            staged = Path(handle.name)
            try:
                handle.write(json.dumps(state, separators=(",", ":")).encode("ascii"))
                handle.flush()
                os.fsync(handle.fileno())
                staged.replace(destination)
                fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            finally:
                staged.unlink(missing_ok=True)

    @staticmethod
    def _public_state(state):
        return None if state is None else {
            "instance_id": state["instance_id"],
            "keys": [{field: key[field] for field in
                      ("fingerprint", "public_key", "created_at", "status", "changed_at")}
                     for key in state["keys"]],
            "authority": "local_installation",
        }

    def info(self):
        return self._public_state(self._read())

    def create(self, passphrase, publish):
        with self._exclusive():
            if self._read() is not None:
                raise LookupError("Signing identity already exists")
            key = Ed25519PrivateKey.generate()
            state = {"instance_id": str(uuid4()), "encrypted_key": _protect(key, passphrase), "keys": [_entry(key)]}
            publish(lambda: self._write(state))
            return self._public_state(state)

    def rotate(self, passphrase, new_passphrase, publish):
        with self._exclusive():
            state = self._read()
            if state is None or len(state["keys"]) >= MAX_HISTORY:
                raise LookupError("Signing identity unavailable or history full")
            _unlock(state, passphrase)
            current = state["keys"][-1]
            if current["status"] == "active":
                current.update(status="retired", changed_at=_now())
            key = Ed25519PrivateKey.generate()
            state["encrypted_key"] = _protect(key, new_passphrase)
            state["keys"].append(_entry(key))
            publish(lambda: self._write(state))
            return self._public_state(state)

    def revoke(self, passphrase, fingerprint, publish):
        with self._exclusive():
            state = self._read()
            if state is None:
                raise LookupError("Signing identity unavailable")
            _unlock(state, passphrase)
            target = next((key for key in state["keys"] if key["fingerprint"] == fingerprint), None)
            if target is None or target["status"] == "revoked":
                raise LookupError("Unknown or previously revoked key")
            target.update(status="revoked", changed_at=_now())
            publish(lambda: self._write(state))
            return self._public_state(state)

    def sign(self, artifact, passphrase, version, publish):
        with self._exclusive():
            state = self._read()
            if state is None or state["keys"][-1]["status"] != "active":
                raise LookupError("No active signing key")
            key = _unlock(state, passphrase)
            public = _public(key)
            manifest = canonical_manifest({
                "schema": "nexus.seal.v1", "instance_id": state["instance_id"], "generation": "NX-001",
                "version": version, "created_at": _now(), "sha256": sha256(artifact).hexdigest(),
                "key_sha256": sha256(public).hexdigest(),
            })
            signature = key.sign(DOMAIN + manifest).hex()
            receipt = {
                "manifest": manifest.decode("ascii"),
                "public_key": public.hex(),
                "signature": signature,
            }
            stamp = json.loads(manifest)["created_at"].replace("-", "").replace(":", "")
            name = f"{stamp}-{sha256(manifest).hexdigest()}.json"
            issued = self._receipt_directory()
            if issued and not (issued / name).exists() and len(self._receipt_names(issued)) >= MAX_RECEIPTS:
                raise LookupError("Local seal receipt limit reached")

            def persist():
                folder = self._receipt_directory(create=True)
                self._write(receipt, folder / name)
                return {**receipt, "receipt": name}

            return publish(persist)

    def _receipt_directory(self, create=False):
        self._directory()
        folder = self.root / "issued"
        if create:
            folder.mkdir(mode=0o700, exist_ok=True)
        try:
            entry = folder.lstat()
        except FileNotFoundError:
            return None
        if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != os.getuid() or entry.st_mode & 0o077:
            raise OSError("Unsafe issuer history directory")
        return folder

    @staticmethod
    def _receipt_names(folder):
        return [path.name for path in folder.iterdir() if RECEIPT_NAME.fullmatch(path.name)]

    def receipts(self):
        try:
            folder = self._receipt_directory()
        except FileNotFoundError:
            return []
        return [] if folder is None else sorted(self._receipt_names(folder), reverse=True)[:100]

    def receipt(self, name):
        if not RECEIPT_NAME.fullmatch(name):
            raise LookupError("Unknown seal receipt")
        try:
            folder = self._receipt_directory()
        except FileNotFoundError as error:
            raise LookupError("Unknown seal receipt") from error
        if folder is None:
            raise LookupError("Unknown seal receipt")
        try:
            fd = os.open(folder / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError as error:
            raise LookupError("Unknown seal receipt") from error
        with os.fdopen(fd, "rb") as handle:
            entry = os.fstat(handle.fileno())
            if not stat.S_ISREG(entry.st_mode) or entry.st_uid != os.getuid() or entry.st_mode & 0o077:
                raise OSError("Unsafe seal receipt")
            raw = handle.read(8193)
        if len(raw) > 8192:
            raise ValueError("Oversized seal receipt")
        record = json.loads(raw)
        manifest = record["manifest"].encode("ascii")
        observed = verify_seal(manifest, b"", bytes.fromhex(record["public_key"]), bytes.fromhex(record["signature"]))
        if not observed.signature_valid or not observed.fingerprint_matches or name[17:81] != sha256(manifest).hexdigest():
            raise ValueError("Seal receipt failed verification")
        return {**{field: record[field] for field in ("manifest", "public_key", "signature")}, "receipt": name}

    def key_status(self, public, instance_id):
        state = self._read()
        if not state or state["instance_id"] != instance_id:
            return "unknown"
        return next((key["status"] for key in state["keys"]
                     if key["public_key"] == public.hex()), "unknown")
