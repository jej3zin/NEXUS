"""Bind verified temporary attachments to one chat preparation."""
import asyncio
from dataclasses import dataclass

from nexus.chat_upload import IMAGES, MIB, actions, declaration


@dataclass(frozen=True)
class RawAttachment:
    kind: str
    data: bytes


def take(uploads, key, preflight, canceled):
    """Preflight the declared bundle before consuming bytes; preserve its epoch."""
    guardian = uploads.guardian
    with guardian.lock:
        if canceled():
            raise InterruptedError("Chat attachment preparation canceled")
        receipt = uploads.status(key)
        if not receipt["complete"]:
            raise ValueError("Incomplete chat upload")
        specs = declaration([{k: f[k] for k in ("kind", "size", "digest")} for f in receipt["files"]])
        epoch = guardian.epoch
        encoded_bytes = sum(4*((size+2)//3) for _, size, _ in specs)
        image_count = sum(kind in IMAGES for kind, _, _ in specs)
        preflight(encoded_bytes, image_count)
        if canceled():
            raise InterruptedError("Chat attachment preparation canceled")
        with guardian.authorized_publication(epoch, actions(specs)):
            observed, files = uploads.consume(key)
            if observed != epoch:
                raise PermissionError("Chat upload authorization changed")
            result = [RawAttachment(kind, data) for kind, data in files]
        return epoch, result, 8*MIB if all(a.kind in IMAGES for a in result) else 2*MIB


async def cleanup_loop(uploads, interval=10):
    """Expire idle or revoked bundles even without a subsequent request."""
    while True:
        await asyncio.sleep(interval)
        uploads.cleanup()
