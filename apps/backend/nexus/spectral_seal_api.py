from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, ValidationError
from starlette.concurrency import run_in_threadpool

from nexus.intelligence import authorize
from nexus.seal_identity import SealIdentity
from nexus.spectral_seal import MAX_ARTIFACT, MAX_MANIFEST, VerificationUnavailable, parse_manifest, verify_seal

router = APIRouter(prefix="/api/v1/seals")

# Length (big endian), Ed25519 public key, signature, manifest, artifact.
HEADER_BYTES = 2 + 32 + 64
MAX_REQUEST = HEADER_BYTES + MAX_MANIFEST + MAX_ARTIFACT


def _authority(request, action):
    guardian = request.app.state.core.guardian
    with guardian.lock:
        authorize(request, action)
        epoch = guardian.epoch

    def publish(operation):
        return guardian.commit_if_current(epoch, operation)

    return SealIdentity(request.app.state.db.parent), publish


async def _bounded_request(request, limit, content_type):
    if request.headers.get("content-type", "").partition(";")[0] != content_type:
        raise HTTPException(415, "Unsupported seal payload format")

    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > limit:
            raise HTTPException(413, "Seal data exceeds size limit")
        payload.extend(chunk)
    return payload


@router.post("/verify")
async def verify(request: Request):
    identity, publish = _authority(request, "seals.verify")
    payload = await _bounded_request(request, MAX_REQUEST, "application/octet-stream")
    manifest_end = HEADER_BYTES + int.from_bytes(payload[:2], "big")
    if not HEADER_BYTES < manifest_end <= min(HEADER_BYTES + MAX_MANIFEST, len(payload)):
        raise HTTPException(422, "Invalid seal data")

    if len(payload) - manifest_end > MAX_ARTIFACT:
        raise HTTPException(413, "Artifact exceeds size limit")

    manifest = bytes(payload[HEADER_BYTES:manifest_end])
    public = bytes(payload[2:34])
    try:
        result = await run_in_threadpool(
            verify_seal, manifest, bytes(payload[manifest_end:]), public, bytes(payload[34:HEADER_BYTES]),
        )
    except ValueError as error:
        raise HTTPException(422, "Invalid seal data") from error
    except VerificationUnavailable as error:
        raise HTTPException(503, "Seal verification unavailable") from error

    trust = result.trust
    if result.signature_valid and result.fingerprint_matches:
        try:
            trust = await run_in_threadpool(identity.key_status, public, parse_manifest(manifest)["instance_id"])
        except (OSError, ValueError, KeyError, TypeError):
            trust = "unavailable"
    try:
        return publish(lambda: {**asdict(result), "integrity_valid": result.integrity_valid, "trust": trust})
    except PermissionError as error:
        raise HTTPException(403, "Seal verification revoked") from error



class IdentityControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirmed: StrictBool
    passphrase: SecretStr = Field(max_length=256)


class Rotation(IdentityControl):
    new_passphrase: SecretStr = Field(max_length=256)


class Revocation(IdentityControl):
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


def _password(secret):
    value = secret.get_secret_value().encode("utf-8")
    if not 16 <= len(value) <= 256:
        raise HTTPException(422, "Passphrase must contain 16 to 256 UTF-8 bytes")
    return value


def _perform(operation):
    try:
        return operation()
    except BlockingIOError as error:
        raise HTTPException(409, "Signing identity is busy") from error
    except PermissionError as error:
        raise HTTPException(403, "Signing authorization revoked or identity is unsafe") from error
    except LookupError as error:
        if isinstance(error, KeyError):
            raise HTTPException(503, "Invalid identity state") from error
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, "Passphrase rejected or identity data invalid") from error
    except (OSError, TypeError, VerificationUnavailable) as error:
        raise HTTPException(503, "Signing identity unavailable") from error


async def _confirmed(request, model):
    payload = await _bounded_request(request, 4096, "application/json")
    try:
        body = model.model_validate_json(payload)
    except ValidationError as error:
        raise HTTPException(422, "Invalid identity control data") from error
    if not body.confirmed:
        raise HTTPException(403, "Explicit confirmation required")
    return body


@router.get("/identity")
def identity_info(request: Request):
    identity, publish = _authority(request, "seals.verify")
    return _perform(lambda: publish(lambda info=identity.info(): info))


@router.post("/identity", status_code=201)
async def create_identity(request: Request):
    body = await _confirmed(request, IdentityControl)
    identity, publish = _authority(request, "seals.manage")
    return await run_in_threadpool(_perform, lambda: identity.create(_password(body.passphrase), publish))


@router.post("/identity/rotate")
async def rotate_identity(request: Request):
    body = await _confirmed(request, Rotation)
    identity, publish = _authority(request, "seals.manage")
    return await run_in_threadpool(_perform, lambda: identity.rotate(_password(body.passphrase), _password(body.new_passphrase), publish))


@router.post("/identity/revoke")
async def revoke_key(request: Request):
    body = await _confirmed(request, Revocation)
    identity, publish = _authority(request, "seals.manage")
    return await run_in_threadpool(_perform, lambda: identity.revoke(_password(body.passphrase), body.fingerprint, publish))


@router.post("/sign")
async def sign(request: Request):
    if request.headers.get("x-nexus-confirmed") != "true":
        raise HTTPException(403, "Explicit confirmation required")
    identity, publish = _authority(request, "seals.sign")
    payload = await _bounded_request(request, 2 + 256 + MAX_ARTIFACT, "application/octet-stream")
    end = 2 + int.from_bytes(payload[:2], "big")
    if not 18 <= end <= min(258, len(payload)):
        raise HTTPException(422, "Invalid signing data")
    if len(payload) - end > MAX_ARTIFACT:
        raise HTTPException(413, "Artifact exceeds size limit")
    passphrase, artifact = bytes(payload[2:end]), bytes(payload[end:])
    return await run_in_threadpool(_perform, lambda: identity.sign(artifact, passphrase, request.app.version, publish))



@router.get("/issued")
def list_issued(request: Request):
    identity, publish = _authority(request, "seals.verify")
    return _perform(lambda: publish(lambda items=identity.receipts(): {"items": items}))


@router.get("/issued/{name}")
def read_issued(name: str, request: Request):
    identity, publish = _authority(request, "seals.verify")
    return _perform(lambda: publish(lambda record=identity.receipt(name): record))
