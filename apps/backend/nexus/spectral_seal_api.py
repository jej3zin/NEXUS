from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from nexus.intelligence import authorize
from nexus.spectral_seal import MAX_ARTIFACT, MAX_MANIFEST, VerificationUnavailable, verify_seal

router = APIRouter(prefix="/api/v1/seals")

# Length (big endian), Ed25519 public key, signature, manifest, artifact.
HEADER_BYTES = 2 + 32 + 64
MAX_REQUEST = HEADER_BYTES + MAX_MANIFEST + MAX_ARTIFACT


@router.post("/verify")
async def verify(request: Request):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, "seals.verify")
        epoch = guardian.epoch
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "Expected binary seal data")

    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > MAX_REQUEST:
            raise HTTPException(413, "Seal data exceeds size limit")
        payload.extend(chunk)

    manifest_end = HEADER_BYTES + int.from_bytes(payload[:2], "big")
    if not HEADER_BYTES < manifest_end <= min(HEADER_BYTES + MAX_MANIFEST, len(payload)):
        raise HTTPException(422, "Invalid seal data")

    if len(payload) - manifest_end > MAX_ARTIFACT:
        raise HTTPException(413, "Artifact exceeds size limit")

    try:
        result = await run_in_threadpool(
            verify_seal, bytes(payload[HEADER_BYTES:manifest_end]), bytes(payload[manifest_end:]),
            bytes(payload[2:34]), bytes(payload[34:HEADER_BYTES]),
        )
    except ValueError as error:
        raise HTTPException(422, "Invalid seal data") from error
    except VerificationUnavailable as error:
        raise HTTPException(503, "Seal verification unavailable") from error

    try:
        return guardian.commit_if_current(epoch, lambda: {
            **asdict(result), "integrity_valid": result.integrity_valid, "trust": result.trust,
        })
    except PermissionError as error:
        raise HTTPException(403, "Seal verification revoked") from error
