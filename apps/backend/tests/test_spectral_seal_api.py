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
            "integrity_valid": True, "trust": "not_evaluated",
        }
        tampered = client.post(endpoint, headers=headers, content=prefix + b"changed").json()
        assert tampered["signature_valid"] and not tampered["artifact_matches"] and not tampered["integrity_valid"]
        assert client.post(endpoint, headers=headers, content=b"short").status_code == 422
        assert client.post(endpoint, headers=headers, content=b"\0" * (MAX_REQUEST + 1)).status_code == 413
        assert client.post(endpoint, content=body).status_code == 415
        assert client.post("/api/v1/guardian/stop").status_code == 200
        assert client.post(endpoint, headers=headers, content=body).status_code == 403
