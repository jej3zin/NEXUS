from hashlib import sha256

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from nexus.main import app
from nexus.spectral_seal import DOMAIN, canonical_manifest
from nexus.spectral_seal_api import MAX_REQUEST


def test_local_seal_integrity_and_authorization(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    artifact = b"offline document"
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes_raw()
    manifest = canonical_manifest({
        "schema": "nexus.seal.v1",
        "instance_id": "12345678-1234-1234-1234-123456789abc",
        "generation": "NX-001",
        "version": "1.0.0",
        "created_at": "2026-11-30T00:00:00Z",
        "sha256": sha256(artifact).hexdigest(),
        "key_sha256": sha256(public).hexdigest(),
    })
    prefix = len(manifest).to_bytes(2, "big") + public + key.sign(DOMAIN + manifest) + manifest
    body = prefix + artifact
    endpoint = "/api/v1/seals/verify"
    headers = {"Content-Type": "application/octet-stream"}

    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.post(endpoint, headers=headers, content=body).status_code == 401
        client.headers["Authorization"] = "Bearer " + (tmp_path / "nexus/foundation/api-token").read_text()
        response = client.post(endpoint, headers=headers, content=body)
        assert response.status_code == 200
        assert response.json() == {
            "signature_valid": True, "artifact_matches": True, "fingerprint_matches": True,
            "integrity_valid": True, "trust": "unknown",
        }
        tampered = client.post(endpoint, headers=headers, content=prefix + b"changed").json()
        assert tampered["signature_valid"] and not tampered["artifact_matches"] and not tampered["integrity_valid"]
        assert client.post(endpoint, headers=headers, content=b"short").status_code == 422
        assert client.post(endpoint, headers=headers, content=b"\0" * (MAX_REQUEST + 1)).status_code == 413
        assert client.post(endpoint, content=body).status_code == 415
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(endpoint, headers=headers, content=body).status_code == 403


def test_local_identity_custody_signing_rotation_and_revocation(tmp_path, monkeypatch):
    from base64 import b64decode
    import json
    from nexus.spectral_key_protection import MAGIC

    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    root = tmp_path / "nexus/foundation"
    base = "/api/v1/seals"
    password = "test-only phrase 123"
    next_password = "test-only phrase 456"
    artifact = b"local manuscript"
    create = {"confirmed": True, "passphrase": password}
    headers = {"Content-Type": "application/octet-stream", "X-Nexus-Confirmed": "true"}

    def sign_payload(secret):
        encoded = secret.encode()
        return len(encoded).to_bytes(2, "big") + encoded + artifact

    with TestClient(app, base_url="http://127.0.0.1") as client:
        client.headers["Authorization"] = "Bearer " + (root / "api-token").read_text()
        assert client.get(base + "/identity").json() is None
        assert client.post(base + "/identity", json={**create, "confirmed": False}).status_code == 403
        too_long = password * 20
        rejected = client.post(base + "/identity", json={**create, "passphrase": too_long})
        assert rejected.status_code == 422 and too_long not in rejected.text
        identity = client.post(base + "/identity", json=create)
        assert identity.status_code == 201
        instance = identity.json()
        first = instance["keys"][0]
        assert "encrypted_key" not in identity.text
        state = root / "seal-identity/identity.json"
        assert state.parent.stat().st_mode & 0o777 == 0o700
        assert state.stat().st_mode & 0o777 == 0o600
        assert b64decode(json.loads(state.read_bytes())["encrypted_key"]).startswith(MAGIC)
        assert client.post(base + "/identity", json=create).status_code == 409
        assert client.post(base + "/sign", headers=headers, content=sign_payload(next_password)).status_code == 422
        assert client.post(base + "/sign", headers={**headers, "X-Nexus-Confirmed": "false"},
                           content=sign_payload(password)).status_code == 403
        seal_response = client.post(base + "/sign", headers=headers, content=sign_payload(password))
        assert seal_response.status_code == 200
        seal = seal_response.json()
        receipt = seal["receipt"]
        assert client.get(base + "/issued").json() == {"items": [receipt]}
        assert client.get(base + "/issued/" + receipt).json() == seal
        assert artifact not in (root / "seal-identity/issued" / receipt).read_bytes()
        manifest = seal["manifest"].encode()
        assert json.loads(manifest)["instance_id"] == instance["instance_id"]
        packet = (len(manifest).to_bytes(2, "big") + bytes.fromhex(seal["public_key"])
                  + bytes.fromhex(seal["signature"]) + manifest + artifact)
        verified = client.post(base + "/verify", content=packet, headers=headers).json()
        assert verified["integrity_valid"] and verified["trust"] == "active"

        rotated = client.post(base + "/identity/rotate", json={**create, "new_passphrase": next_password}).json()
        assert rotated["instance_id"] == instance["instance_id"]
        assert [key["status"] for key in rotated["keys"]] == ["retired", "active"]
        assert client.post(base + "/verify", content=packet, headers=headers).json()["trust"] == "retired"
        assert client.post(base + "/identity/revoke", json={
            "confirmed": True, "passphrase": next_password, "fingerprint": first["fingerprint"],
        }).status_code == 200
        revoked = client.post(base + "/verify", content=packet, headers=headers).json()
        assert revoked["integrity_valid"] and revoked["trust"] == "revoked"
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(base + "/sign", headers=headers, content=sign_payload(next_password)).status_code == 403
