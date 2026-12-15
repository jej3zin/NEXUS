"""Bind verified temporary attachments to one chat preparation."""
import asyncio
import logging
import sqlite3
from dataclasses import dataclass

from nexus.chat_upload import IMAGES, MIB, declaration

logger = logging.getLogger(__name__)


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
        # consume owns the publication lease. RuntimeGuardian's control lock
        # is not reentrant; nesting another lease here would deadlock.
        observed, files = uploads.consume(key, expected_epoch=epoch)
        if observed != epoch:
            raise PermissionError("Chat upload authorization changed")
        result = [RawAttachment(kind, data) for kind, data in files]
        return epoch, result, 8*MIB if all(a.kind in IMAGES for a in result) else 2*MIB


async def cleanup_loop(uploads, interval=10):
    """Expire idle or revoked bundles even without a subsequent request."""
    while True:
        await asyncio.sleep(interval)
        # Disk/Guardian checks may block. Never run them on the HTTP event loop.
        pending = asyncio.create_task(asyncio.to_thread(uploads.cleanup))
        try:
            await asyncio.shield(pending)
        except (sqlite3.Error, OSError, RuntimeError, ValueError) as error:
            logger.warning("Temporary upload cleanup unavailable: %s", type(error).__name__)
        finally:
            # Cancellation must not close descriptors while cleanup is in flight.
            await asyncio.gather(pending, return_exceptions=True)
